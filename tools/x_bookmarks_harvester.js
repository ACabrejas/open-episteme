// Paste once on x.com/i/bookmarks, scroll, then run xBookmarks.download().
// Only observes Bookmarks responses loaded by this tab. xBookmarks.stop() restores the originals.
(() => {
  if (window.xBookmarks) return console.info("Already active", xBookmarks.size);
  const tweets = new Map(), original = window.fetch, xhr = XMLHttpRequest.prototype, open = xhr.open;
  const matches = url => {
    const u = new URL(url, location.href);
    return /(^|\.)x\.com$/.test(u.hostname) && /\/graphql\/[^/]+\/Bookmarks?(?:Timeline|FolderTimeline|SearchTimeline)?\/?$/i.test(u.pathname);
  };
  function collect(node) {
    if (!node || typeof node !== "object") return;
    if (node.tweet_results?.result) {
      const result = node.tweet_results.result, t = result.tweet || result, l = t.legacy;
      const user = t.core?.user_results?.result, u = user?.core || user?.legacy;
      const note = t.note_tweet?.note_tweet_results?.result, id = t.rest_id || l?.id_str;
      const text = note?.text || l?.full_text, handle = u?.screen_name || "i";
      if (id && text && !user?.legacy?.protected && !user?.privacy?.protected) {
        const links = [...(l?.entities?.urls || []), ...(note?.entity_set?.urls || [])];
        tweets.set(id, {id, url: "https://x.com/" + handle + "/status/" + id,
          text, author: {name: u?.name, screen_name: handle}, created_at: l?.created_at,
          urls: links.map(({url, expanded_url}) => ({url, expanded_url}))});
      }
      return;
    }
    Object.values(node).forEach(collect);
  }
  window.fetch = async function (...args) {
    const response = await original.apply(this, args);
    try {
      if (matches(response.url || args[0]?.url || args[0]))
        response.clone().json().then(collect).catch(console.warn);
    } catch (e) { console.warn(e); }
    return response;
  };
  xhr.open = function (method, url, ...rest) {
    if (matches(url)) this.addEventListener("load", () => {
      try { collect(this.responseType === "json" ? this.response : JSON.parse(this.responseText)); }
      catch (e) { console.warn(e); }
    }, {once: true});
    return open.call(this, method, url, ...rest);
  };
  window.xBookmarks = {
    get size() { return tweets.size; },
    download() {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify([...tweets.values()], null, 2)], {type:"application/json"}));
      a.download = "x_bookmarks.json"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      return tweets.size;
    },
    stop() { window.fetch = original; xhr.open = open; delete window.xBookmarks; }
  };
  console.info("Scroll to load bookmarks. Check xBookmarks.size, then run xBookmarks.download().");
})();
