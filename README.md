# cordeauhugo.com

Source of my website, <https://www.cordeauhugo.com>. GitHub rebuilds the site by itself about a minute after any change to this repository.

## How to change things

| I want to…                                      | What to do                                              |
| ----------------------------------------------- | ------------------------------------------------------- |
| Change the bio or postal address                | edit `index.md`                                         |
| Add or edit a paper                             | edit `research.md`                                      |
| Add an op-ed or an interview                    | edit `media.md`                                         |
| Replace my CV                                   | save it as `Dropbox\0. Research\CV\Hugo_Cordeau_CV.pdf`: the site follows within the hour (see **The CV** below) |
| Change my title, e-mail, menu or profile links  | edit `_config.yml` (the Email line of `index.md` copies the e-mail from there: leave `{{ site.email }}` as it is) |
| Change the photo                                | see **The photo** below                                 |
| Change colours or fonts                         | edit the top of `assets/css/site.css`                   |

On github.com: open the file, click the pencil, edit, then **Commit changes**.

### The CV

The site's CV always comes from `C:\Users\Hugo\Dropbox\0. Research\CV\Hugo_Cordeau_CV.pdf`. Save a new version there and it goes online by itself:

- Every hour, the Windows task **Website CV update** (Task Scheduler) runs `_tools/update_cv.py --auto` on my desktop. When the CV has changed, it copies it to `cv.pdf`, commits and pushes; the site shows it about a minute later. A CV saved less than two minutes earlier waits for the next hour (Dropbox may still be writing it). The task runs only while I am logged in, and catches up after the PC wakes.
- It refuses to publish a CV that prints a phone number. If it cannot publish (that, or GitHub out of reach), a message box says why, once per problem, and it tries again every hour.
- What it did is in `_tools/update_cv_log.txt` (on my computer only, not on GitHub).
- To publish at once: run `_tools/update_cv.py` in Spyder (the whole file).
- To stop it: Task Scheduler → **Website CV update** → Disable (or Delete).

### A paper (copy into `research.md`)

```markdown
### Title of the Paper
with [Co-author One](https://address-of-their-website) and Co-author Two<br>
*Journal Name*, 2027 · [Paper](papers/my-paper.pdf)

<details>
<summary>Abstract</summary>
<p>The abstract, as one paragraph.</p>
</details>
```

Leave out the lines that do not apply. A co-author's name is a link when written as `[Name](address)`, plain text otherwise.

To link a PDF: first give the file a simple name, with no brackets or spaces (for example `my-paper.pdf`). Then on github.com open the `papers` folder and use **Add file → Upload files**. The name in the link must match the file name exactly, capitals included. Once the site has rebuilt, click the link on the Research page to check that it opens.

### A media item (copy into `media.md`)

```markdown
- [Title of the piece](https://address-of-the-piece), Name of the Outlet, DD/MM/YYYY
```

If a title contains the character `|`, write a dash instead: a `|` would turn the line into a table.

### The photo

The pages do not show `photo.jpeg` itself but pictures cut from it, kept in `assets/img/`. This one is done on my computer, not on github.com:

1. Replace `photo.jpeg` in the site folder.
2. Open `_tools/make_images.py`. The three crop boxes (`PORTRAIT_BOX`, `AVATAR_BOX`, `CARD_BOX`) are in pixels of the current 2048 × 1536 photo: set them for the new photo, then run the file. Keep the shape of each box, or the picture comes out stretched: portrait 4 wide by 5 high, avatar square, card 1200 wide by 630 high.
3. Look at the new pictures in `assets/img/`, then put them on GitHub: open the `assets/img` folder there and use **Add file → Upload files**. Upload `photo.jpeg` at the top level the same way.

## What is in here

| File or folder        | Role                                                                    |
| --------------------- | ----------------------------------------------------------------------- |
| `index.md`, `research.md`, `media.md` | the three pages                                         |
| `cv.pdf`              | the CV behind the "CV" menu item, a copy of `Dropbox\0. Research\CV\Hugo_Cordeau_CV.pdf`, kept up to date by `_tools/update_cv.py` |
| `papers/`             | PDFs of my papers, linked from `research.md`. The `.gitkeep` file inside only keeps the folder on GitHub while it is empty: leave it. |
| `_config.yml`         | name, title, e-mail, menu, profile links                                |
| `_layouts/`           | the frame around every page (sidebar, menu, footer)                     |
| `assets/`             | the stylesheet and the pictures used by the pages                       |
| `photo.jpeg`          | the original photo; the pictures in `assets/img/` are cut from it       |
| `favicon.ico`         | the small icon in the browser tab, made by `_tools/make_images.py`      |
| `404.md`              | the "page not found" page                                               |
| `old-links/`          | sends visitors of the old site's addresses (`/cv`, the old media page) to the new ones |
| `CNAME`               | tells GitHub the site lives at www.cordeauhugo.com. Do not delete it.   |
| `_tools/`             | helper scripts, run on my computer: `update_cv.py`, `make_images.py`, `check_links.py`, `preview.py` |

## Hosting

- Served by GitHub Pages from the `main` branch of this repository.
- The domain `cordeauhugo.com` is registered at Wix. Its DNS points here: four `A` records for `cordeauhugo.com` (185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153) and a `CNAME` record sending `www` to `hugo-econ.github.io`.
- HTTPS: GitHub issues and renews the certificate by itself, and **Enforce HTTPS** is ticked in **Settings → Pages**. After any change to the DNS records, GitHub can take about an hour to follow; browsers show a certificate warning in the meantime.
- If the site stops updating, look at the **Actions** tab of this repository: a red cross there shows the error.
