const app = document.getElementById('app'), off = document.getElementById('off');
const show = () => { off.hidden = navigator.onLine; };
document.getElementById('retry').addEventListener('click', () => { if (navigator.onLine) { app.src = app.src; } show(); });
addEventListener('online', () => { app.src = app.src; show(); });
addEventListener('offline', show);
show();
