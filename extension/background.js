const SITE = 'https://nanayawdanquah928-collab.github.io/slide-study/';

// Clicking the toolbar icon opens the side panel.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

// Right-click the toolbar icon for a full-size tab.
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: 'tab', title: 'Open Slide study in a full tab', contexts: ['action'] });
});
chrome.contextMenus.onClicked.addListener(info => {
  if (info.menuItemId === 'tab') chrome.tabs.create({ url: SITE });
});
