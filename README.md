# Slide study

A study app for lecture slides. Open a PDF, PowerPoint (.pptx) or Word (.docx) file and study it with an AI tutor beside your slides: ask about the slide on screen, make study notes, take quizzes and review flashcards. Slides are hidden while a quiz or flashcard session is running.

## Two versions, one file

- **Free version (this site):** https://nanayawdanquah928-collab.github.io/slide-study/
  The AI runs on your own device in the browser, using an open-source model (Qwen) through [WebLLM](https://github.com/mlc-ai/web-llm). No account, no limits. The model downloads once (about 300 MB to 2.3 GB, depending on the size you choose) and is saved in your browser. Needs a recent Chrome or Edge on a computer; phones may be slow or unsupported. It reads slide text only, and is less capable than Claude.
- **Claude version:** https://claude.ai/artifact/TRKv4HEGdjnxcEhVnM2n1h
  The same app on claude.ai, using Claude on each person's own Claude account. Smarter answers and it can see pictures on slides; usage limits of each account apply.

`index.html` decides which AI to use by where it is opened.

## Browser extension (Edge or Chrome)

An AI tutor in the browser's side panel. Open a lecture PDF in the browser as usual, click the Slide study icon, and the tutor reads that PDF and follows the page you're on. There is no slide preview in the panel: you read in the browser's own PDF reader.

1. Download https://nanayawdanquah928-collab.github.io/slide-study/slide-study-extension.zip and unzip it somewhere you'll keep it.
2. Go to `edge://extensions` (or `chrome://extensions`) and turn on **Developer mode**.
3. Click **Load unpacked** and pick the `slide-study-extension` folder.
4. Click **Details** under Slide study and turn on **Allow access to file URLs** (for PDFs saved on your computer).
5. Pin Slide study from the puzzle-piece menu and click its icon.

With the extension you can use **Claude with your own API key** (paste it into the panel the first time; get one at console.anthropic.com; roughly 1-5 US cents per question; the key stays in your browser) or the free on-device AI.

How it follows the page: browser PDF readers don't tell extensions which page is showing, so about once a second the panel takes a picture of the PDF tab and compares it with the PDF's pages, all on your computer. If it's ever wrong, use the arrows at the top of the panel.

The panel loads the live site (`index.html?panel=1`), so it always has the newest version. Its source is in `extension/`.

## Privacy

Files are read in the browser and kept in that browser only. In the free version nothing is uploaded. In the Claude version, slide text is sent to Claude only when you use an AI feature.

## Hosting

GitHub Pages, from the `main` branch, root folder. Everything is in `index.html`.
