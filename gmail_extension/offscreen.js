let audio = null;
chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "offscreen-play") {
    if (audio) audio.pause();
    audio = new Audio(msg.url);
    audio.play().catch(() => {});
  } else if (msg.type === "offscreen-stop" && audio) {
    audio.pause();
  }
});
