Slide study - browser extension (Microsoft Edge or Chrome)

What it does
- Open your lecture PDF in the browser like you normally do.
- Click the Slide study icon: the AI tutor opens in the side panel.
- It reads the PDF that's open in your tab and follows the page you're on,
  so "explain this page" is about the page in front of you.
- If it ever shows the wrong page, use the arrows at the top of the panel.

Install
1. Unzip this folder somewhere you'll keep it (don't delete it later).
2. Edge: go to edge://extensions   Chrome: go to chrome://extensions
3. Turn on "Developer mode".
4. Click "Load unpacked" and pick the unzipped slide-study-extension folder.
5. Click "Details" under Slide study and turn on "Allow access to file URLs".
   (Needed for PDFs saved on your computer, e.g. ones you double-click to open.)
6. Click the puzzle-piece icon in the toolbar and pin Slide study.

Claude or the free AI
- The first time you open the panel, it asks for a Claude API key.
  Get one at console.anthropic.com (sign up, add a little credit under
  Billing, then create a key under API keys) and paste it into the panel.
  Each person needs their own key. It costs roughly 1-5 US cents per question.
- Your key is saved only in this browser on this computer. Never paste it into
  a chat or share it. To change or remove it, click "Claude" at the top of the panel.
- Or pick "Use the free AI instead": it runs on your own computer, costs
  nothing, but is less smart and needs a laptop whose graphics chip the
  browser can use. The first time, it downloads the AI model once.

Good to know
- With Claude, your question, the PDF's text and pictures of the pages go to
  Claude (Anthropic) to get the answer. With the free AI nothing leaves your computer.
- To follow your page, it looks at the PDF tab about once a second. Those
  pictures stay on your computer; only pages you ask about go to Claude.
- Right-click the icon > "Open Slide study in a full tab" for the full app.
