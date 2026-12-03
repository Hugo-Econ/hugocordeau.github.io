# %% Setup
"""Build a local copy of the site to check its look before publishing.

    python _tools/preview.py                    build once into a temporary folder
    python _tools/preview.py --serve            build and serve at http://localhost:4000
    python _tools/preview.py --serve --baseurl /hugocordeau.github.io

GitHub Pages builds the real site with Jekyll. This script only imitates the
few Jekyll features the site uses (front matter, a small part of Liquid,
Markdown, links between pages). The published site is the reference.
"""
import argparse
import html
import json
import mimetypes
import re
import shutil
import tempfile
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml
from markdown_it import MarkdownIt

SITE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = Path(tempfile.gettempdir()) / "cordeauhugo_preview_site"   # outside Dropbox on purpose
PAGE_SUFFIXES = {".md", ".html"}
NEVER_PUBLISHED = {"CNAME", ".gitignore"}


# %% Liquid: cut a template into text, outputs {{ }} and tags {% %}
TAG_PATTERN = re.compile(r"(\{\{-?.*?-?\}\}|\{%-?.*?-?%\})", re.DOTALL)


def split_template(source):
    pieces = []
    strip_start_of_next_text = False
    for part in TAG_PATTERN.split(source):
        is_output = part.startswith("{{")
        is_tag = part.startswith("{%")
        if not is_output and not is_tag:
            text = part.lstrip() if strip_start_of_next_text else part
            strip_start_of_next_text = False
            pieces.append(["text", text])
            continue

        inner = part[2:-2]
        if inner.startswith("-"):          # {{- or {%- removes the white space before it
            inner = inner[1:]
            if pieces and pieces[-1][0] == "text":
                pieces[-1][1] = pieces[-1][1].rstrip()
        if inner.endswith("-"):            # -}} or -%} removes the white space after it
            inner = inner[:-1]
            strip_start_of_next_text = True

        kind = "output" if is_output else "tag"
        pieces.append([kind, inner.strip()])
    return pieces


def parse_template(source):
    root = []
    current = root
    open_blocks = []   # (block, the list we were filling before the block opened)

    for kind, value in split_template(source):
        if kind in ("text", "output"):
            current.append((kind, value))
            continue

        tag_name, _, rest = value.partition(" ")
        rest = rest.strip()

        if tag_name == "assign":
            name, _, expression = rest.partition("=")
            current.append(("assign", name.strip(), expression.strip()))
        elif tag_name in ("if", "unless"):
            body = []
            block = {"branches": [(rest, tag_name == "unless", body)]}
            current.append(("if", block))
            open_blocks.append((block, current))
            current = body
        elif tag_name in ("elsif", "else"):
            block, _ = open_blocks[-1]
            body = []
            condition = rest if tag_name == "elsif" else None
            block["branches"].append((condition, False, body))
            current = body
        elif tag_name == "for":
            variable, _, iterable = rest.partition(" in ")
            body = []
            block = {"variable": variable.strip(), "iterable": iterable.strip(), "body": body}
            current.append(("for", block))
            open_blocks.append((block, current))
            current = body
        elif tag_name in ("endif", "endunless", "endfor"):
            _, current = open_blocks.pop()
        else:
            raise ValueError(f"Liquid tag not handled by the preview: {tag_name}")

    if open_blocks:
        raise ValueError("A Liquid block (if / unless / for) is never closed")
    return root


# %% Liquid: values, filters and conditions
def split_outside_quotes(text, separator):
    parts = []
    current = ""
    open_quote = None
    position = 0
    while position < len(text):
        character = text[position]
        if open_quote:
            current += character
            if character == open_quote:
                open_quote = None
        elif character in "\"'":
            open_quote = character
            current += character
        elif text.startswith(separator, position):
            parts.append(current)
            current = ""
            position += len(separator)
            continue
        else:
            current += character
        position += 1
    parts.append(current)
    return parts


def look_up(path, context):
    value = context
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def read_value(token, context):
    token = token.strip()
    is_quoted = len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'"
    if is_quoted:
        return token[1:-1]
    if token in ("", "nil", "null"):
        return None
    if token == "true":
        return True
    if token == "false":
        return False
    if re.fullmatch(r"-?\d+", token):
        return int(token)
    return look_up(token, context)


def to_text(value):
    if value is None:
        return ""
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def apply_filter(name, value, arguments, context):
    site = context["site"]
    baseurl = site.get("baseurl") or ""

    if name == "default":
        is_blank = value is None or value is False or value == "" or value == []
        return arguments[0] if is_blank else value
    if name == "append":
        return to_text(value) + to_text(arguments[0])
    if name == "prepend":
        return to_text(arguments[0]) + to_text(value)
    if name == "escape":
        return html.escape(to_text(value), quote=True)
    if name == "strip_newlines":
        return to_text(value).replace("\r", "").replace("\n", "")
    if name == "relative_url":
        return baseurl + to_text(value)
    if name == "absolute_url":
        return (site.get("url") or "") + baseurl + to_text(value)
    if name == "date":
        return value.strftime(arguments[0])
    if name == "jsonify":
        return json.dumps(value, ensure_ascii=False)
    raise ValueError(f"Liquid filter not handled by the preview: {name}")


def evaluate(expression, context):
    steps = split_outside_quotes(expression, "|")
    value = read_value(steps[0], context)
    for step in steps[1:]:
        filter_name, _, argument_text = step.strip().partition(":")
        arguments = []
        if argument_text.strip():
            argument_tokens = split_outside_quotes(argument_text, ",")
            arguments = [read_value(token, context) for token in argument_tokens]
        value = apply_filter(filter_name.strip(), value, arguments, context)
    return value


COMPARISON_PATTERN = re.compile(r"^(.*?)\s+(==|!=|contains)\s+(.*)$")


def test_one_condition(condition, context):
    match = COMPARISON_PATTERN.match(condition.strip())
    if match is None:
        value = evaluate(condition, context)
        return value is not None and value is not False   # Liquid: only nil and false are false

    left = evaluate(match.group(1), context)
    operator = match.group(2)
    right = evaluate(match.group(3), context)
    if operator == "==":
        return left == right
    if operator == "!=":
        return left != right
    return left is not None and right in left


def test_condition(condition, context):
    for alternative in split_outside_quotes(condition, " or "):
        requirements = split_outside_quotes(alternative, " and ")
        if all(test_one_condition(requirement, context) for requirement in requirements):
            return True
    return False


# %% Liquid: render
def render_nodes(nodes, context):
    output = []
    for node in nodes:
        kind = node[0]
        if kind == "text":
            output.append(node[1])
        elif kind == "output":
            output.append(to_text(evaluate(node[1], context)))
        elif kind == "assign":
            context[node[1]] = evaluate(node[2], context)
        elif kind == "if":
            for condition, negate, body in node[1]["branches"]:
                passed = True
                if condition is not None:
                    passed = test_condition(condition, context)
                    if negate:
                        passed = not passed
                if passed:
                    output.append(render_nodes(body, context))
                    break
        elif kind == "for":
            block = node[1]
            items = evaluate(block["iterable"], context) or []
            for index, item in enumerate(items):
                context[block["variable"]] = item
                context["forloop"] = {"first": index == 0, "last": index == len(items) - 1, "index": index + 1}
                output.append(render_nodes(block["body"], context))
    return "".join(output)


def render_liquid(source, context):
    return render_nodes(parse_template(source), dict(context))


# %% Markdown, with heading ids like GitHub Pages makes them
markdown = MarkdownIt("commonmark", {"html": True, "typographer": True})
markdown.enable(["replacements", "smartquotes", "table", "strikethrough"])


def heading_id(heading_text, ids_already_used):
    kept_characters = re.sub(r"[^\w\- \t]", "", heading_text.lower())
    base_id = re.sub(r"[ \t]", "-", kept_characters)
    count = ids_already_used.get(base_id, 0)
    ids_already_used[base_id] = count + 1
    return base_id if count == 0 else f"{base_id}-{count}"


def render_markdown(text):
    tokens = markdown.parse(text)
    ids_already_used = {}
    for position, token in enumerate(tokens):
        if token.type == "heading_open":
            heading_text = tokens[position + 1].content
            token.attrSet("id", heading_id(heading_text, ids_already_used))
    return markdown.renderer.render(tokens, markdown.options, {})


# %% Pages: front matter, address, links between pages
FRONT_MATTER_PATTERN = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n?(.*)\Z", re.DOTALL)
MARKDOWN_LINK_PATTERN = re.compile(r"\]\(([^)\s#]+)(#[^)\s]*)?\)")


def read_front_matter(source_file):
    text = source_file.read_text(encoding="utf-8")
    match = FRONT_MATTER_PATTERN.match(text)
    if match is None:
        return None, text
    front_matter = yaml.safe_load(match.group(1)) or {}
    return front_matter, match.group(2)


def page_address(source_file, front_matter):
    if "permalink" in front_matter:
        return front_matter["permalink"]
    relative_path = source_file.relative_to(SITE_DIR).with_suffix(".html").as_posix()
    if relative_path == "index.html":
        return "/"
    if relative_path.endswith("/index.html"):
        return "/" + relative_path[: -len("index.html")]
    return "/" + relative_path


def output_path_for(address):
    relative_path = address.lstrip("/")
    if address.endswith("/"):
        relative_path += "index.html"
    return relative_path


def point_links_to_built_pages(markdown_text, source_file, addresses, baseurl):
    """[Research](research.md) becomes a link to /research/, as on GitHub Pages."""
    page_folder = source_file.parent

    def replace_link(match):
        target = match.group(1)
        anchor = match.group(2) or ""
        is_external = re.match(r"[a-zA-Z][a-zA-Z0-9+.\-]*:", target) or target.startswith("/")
        if is_external:
            return match.group(0)
        target_file = (page_folder / target).resolve()
        if target_file not in addresses:
            return match.group(0)
        return f"]({baseurl}{addresses[target_file]}{anchor})"

    return MARKDOWN_LINK_PATTERN.sub(replace_link, markdown_text)


# %% Build the whole site
def list_site_files(excluded_names):
    site_files = []
    for path in sorted(SITE_DIR.rglob("*")):
        relative_parts = path.relative_to(SITE_DIR).parts
        is_hidden = any(part.startswith(("_", ".")) for part in relative_parts)
        if path.is_dir() or is_hidden:
            continue
        if relative_parts[0] in excluded_names or path.name in NEVER_PUBLISHED:
            continue
        site_files.append(path)
    return site_files


def build_site(baseurl=""):
    config = yaml.safe_load((SITE_DIR / "_config.yml").read_text(encoding="utf-8"))
    config["baseurl"] = baseurl
    config["time"] = datetime.now()
    excluded_names = set(config.get("exclude") or [])

    layouts = {}
    for layout_file in (SITE_DIR / "_layouts").glob("*.html"):
        layouts[layout_file.stem] = layout_file.read_text(encoding="utf-8")

    pages = []
    static_files = []
    for path in list_site_files(excluded_names):
        front_matter = None
        if path.suffix in PAGE_SUFFIXES:
            front_matter, body = read_front_matter(path)
        if front_matter is None:
            static_files.append(path)
            continue
        address = page_address(path, front_matter)
        pages.append({"file": path, "front_matter": front_matter, "body": body, "address": address})

    # Where each source file ends up, for links written as [text](file.md) or [text](file.pdf).
    addresses = {page["file"].resolve(): page["address"] for page in pages}
    for path in static_files:
        addresses[path.resolve()] = "/" + path.relative_to(SITE_DIR).as_posix()

    built_pages = {}   # "research/index.html" -> the finished HTML
    for page in pages:
        page_data = dict(page["front_matter"])
        page_data["url"] = page["address"]
        context = {"site": config, "page": page_data}

        content = render_liquid(page["body"], context)
        if page["file"].suffix == ".md":
            content = point_links_to_built_pages(content, page["file"], addresses, baseurl)
            content = render_markdown(content)

        layout_name = page_data.get("layout", "default")
        if layout_name:
            context["content"] = content
            content = render_liquid(layouts[layout_name], context)

        built_pages[output_path_for(page["address"])] = content

    static_sources = {}   # "assets/css/site.css" -> the file in the site folder
    for path in static_files:
        static_sources[path.relative_to(SITE_DIR).as_posix()] = path

    return built_pages, static_sources


def write_site(built_pages, static_sources):
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    for relative_path, content in built_pages.items():
        output_file = OUTPUT_DIR / relative_path
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(content, encoding="utf-8")
    for relative_path, source_file in static_sources.items():
        output_file = OUTPUT_DIR / relative_path
        output_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, output_file)


# %% Serve it the way GitHub Pages does (/research finds research.html or research/index.html)
def find_response(request_path, built_pages, static_sources):
    """Return (bytes, status, file name) for a requested address."""
    relative_path = request_path.lstrip("/")
    if relative_path in static_sources:
        return static_sources[relative_path].read_bytes(), 200, relative_path

    index_path = (relative_path.rstrip("/") + "/index.html").lstrip("/")
    for candidate in [relative_path, index_path, relative_path + ".html"]:
        if candidate in built_pages:
            return built_pages[candidate].encode("utf-8"), 200, candidate

    not_found_page = built_pages.get("404.html", "Not found")
    return not_found_page.encode("utf-8"), 404, "404.html"


def make_handler(baseurl):
    build_lock = threading.Lock()

    class PreviewHandler(BaseHTTPRequestHandler):
        def respond(self, send_body):
            request_path = unquote(urlsplit(self.path).path)
            if baseurl:
                if not request_path.startswith(baseurl):
                    self.send_error(404, "Outside the site's base address")
                    return
                request_path = request_path[len(baseurl):] or "/"

            with build_lock:   # rebuild on every request: edits show on reload
                built_pages, static_sources = build_site(baseurl)
            body, status, file_name = find_response(request_path, built_pages, static_sources)

            content_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
            if content_type.startswith("text/"):
                content_type += "; charset=utf-8"

            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if send_body:
                self.wfile.write(body)

        def do_GET(self):
            self.respond(send_body=True)

        def do_HEAD(self):
            self.respond(send_body=False)

        def log_message(self, message_format, *arguments):
            print(self.address_string(), message_format % arguments, flush=True)

    return PreviewHandler


# %% Run
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local preview of the site")
    parser.add_argument("--serve", action="store_true", help="serve the site instead of writing it to disk")
    parser.add_argument("--port", type=int, default=4000)
    parser.add_argument("--baseurl", default="", help="for example /hugocordeau.github.io")
    options = parser.parse_args()

    built_pages, static_sources = build_site(options.baseurl)
    print(f"Built {len(built_pages)} pages and {len(static_sources)} other files", flush=True)

    if options.serve:
        server = ThreadingHTTPServer(("127.0.0.1", options.port), make_handler(options.baseurl))
        print(f"Preview at http://localhost:{options.port}{options.baseurl}/", flush=True)
        server.serve_forever()
    else:
        write_site(built_pages, static_sources)
        print(f"Written to {OUTPUT_DIR}", flush=True)
