import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";

const NAME = "Kriosis";
const TABS = [["", "For you"], ["tech", "Technology"], ["football", "Football"]];
const API_BASE_URL = import.meta.env.VITE_API_URL;

async function api(path, options) {
  const res = await fetch(`${API_BASE_URL}/api${path}`, options);
  const data = await res.json().catch(() => null);

  if (!res.ok || data === null) {
    throw new Error(
      data?.detail || "The server is waking up. Try again in a minute."
    );
  }

  return data;
}
function ago(date) {
  const m = Math.max(0, Math.floor((Date.now() - new Date(date)) / 60000));
  return m < 60 ? `${m}m ago` : m < 1440 ? `${Math.floor(m / 60)}h ago` : `${Math.floor(m / 1440)}d ago`;
}
function Photo({ src, className = "" }) {
  const [broken, setBroken] = useState(false);
  return src && !broken ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} className={`${className} object-cover`} /> : <div className={`${className} photo-fallback`}>✦</div>;
}
function Meta({ a }) {
  const football = a.category === "football";
  return <div className="story-meta"><span className={`category-pill ${football ? "football" : "technology"}`}>{football ? "Football" : "Technology"}</span><span>{a.source}</span><i/><span>{ago(a.published)}</span></div>;
}
function Card({ a, lead = false, index = 0 }) {
  return <a href={`#/news/${a.id}`} className={`story-card ${lead ? "story-card-lead" : ""}`} style={{ "--delay": `${index * 65}ms` }}>
    <div className="story-image-wrap"><Photo src={a.image} className="story-image"/><span className="image-arrow">↗</span></div>
    <div className="story-card-copy"><Meta a={a}/><h2>{a.title}</h2>{lead && a.description && <p>{a.description}</p>}<span className="read-link">Read story <span>→</span></span></div>
  </a>;
}
function Skeleton() { return <div className="news-grid">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton-card"><div className="skeleton-image"/><div className="skeleton-line"/><div className="skeleton-line short"/></div>)}</div>; }
function EmptyState({ error, retry }) { return <div className="empty-state"><div className="empty-icon">{error ? "!" : "⌕"}</div><h3>{error ? "We hit a little snag" : "No stories found"}</h3><p>{error || "Try another search or switch to a different topic."}</p>{error && <button className="button-primary" onClick={retry}>Try again ↻</button>}</div>; }
function TrendingX({ category }) {
  const [posts, setPosts] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let current = true;
    setLoading(true);
    api(`/trending-x?${new URLSearchParams({ category })}`)
      .then(data => { if (current) { setPosts(data); setError(""); } })
      .catch(e => { if (current) setError(e.message); })
      .finally(() => current && setLoading(false));
    const timer = setInterval(() => {
      api(`/trending-x?${new URLSearchParams({ category })}`)
        .then(data => current && setPosts(data))
        .catch(() => {});
    }, 300000);
    return () => { current = false; clearInterval(timer); };
  }, [category]);

  return <section className="trending-x-section">
    <div className="section-heading trending-x-heading">
      <div><span className="eyebrow"><span className="x-live-dot"/> SOCIAL SIGNAL</span><h2>Trending on X <span className="x-mark">𝕏</span></h2></div>
      <span className="section-note">What people are talking about</span>
    </div>
    {loading ? <div className="x-loading">Checking the latest conversations…</div> : posts.length ? <div className="x-post-grid">
      {posts.map(post => {
        const match = post.description?.match(/Likes: ([\d,]+) · Reposts: ([\d,]+)/);
        const username = post.source.replace(/^X · @/, "");
        const body = (post.description || "").split("\n\nLikes:")[0];
        return <article className="x-post-card" key={post.id}>
          <div className="x-post-top"><span className="x-avatar">𝕏</span><div className="x-author"><strong>@{username}</strong><span>{ago(post.published)}</span></div><span className="x-post-badge">TRENDING</span></div>
          <p>{body}</p>
          <div className="x-post-bottom"><span>♡ {match?.[1] || "—"}</span><span>↻ {match?.[2] || "—"}</span><a href={post.url} target="_blank" rel="noopener noreferrer">View post ↗</a></div>
        </article>;
      })}
    </div> : <div className="x-empty-state"><span className="x-empty-icon">𝕏</span><div><strong>{error ? "X feed is temporarily unavailable" : "Your social signal is ready to connect"}</strong><p>{error || "Add an X API bearer token to your backend .env file, then restart the server. Public, relevant posts will appear here."}</p></div></div>}
  </section>;
}

function Home({ category, query }) {
  const [news, setNews] = useState(null); const [error, setError] = useState("");
  const load = () => { setError(""); api(`/news?${new URLSearchParams({ category, q: query })}`).then(setNews).catch(e => setError(e.message)); };
  useEffect(() => {
    let current = true; setNews(null); setError("");
    const fetchNews = () => api(`/news?${new URLSearchParams({ category, q: query })}`).then(d => current && setNews(d)).catch(e => current && setError(e.message));
    fetchNews(); const timer = query ? null : setInterval(fetchNews, 300000);
    return () => { current = false; clearInterval(timer); };
  }, [category, query]);
  if (!news) return error ? <EmptyState error={error} retry={load}/> : <Skeleton/>;
  if (!news.length) return <><EmptyState/>{!query && <TrendingX category={category}/>}</>;
  return <>
    {!query && <section className="welcome-strip"><div><span className="eyebrow"><span className="live-dot"/> THE DAILY BRIEFING</span><h1>Stay curious.<br/><em>Stay informed.</em></h1><p>The stories shaping today, thoughtfully brought together.</p></div><div className="welcome-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-core">K<span>.</span></div><b className="art-star star-a">✳</b><b className="art-star star-b">✦</b><b className="art-star star-c">✧</b></div><div className="welcome-foot"><span>GOOD STORIES. BETTER PERSPECTIVES.</span><span>SCROLL TO EXPLORE ↓</span></div></section>}
    <div className="section-heading"><div><span className="eyebrow">{query ? "SEARCH" : "CURATED FOR YOU"}</span><h2>{query ? `Results for “${query}”` : <>Top stories <span className="heading-spark">✳</span></>}</h2></div><span className="section-note">{query ? `${news.length} stories` : "Fresh perspectives, every day"}</span></div>
    <div className="news-grid">{news.map((a, i) => <Card key={a.id} a={a} lead={i === 0 && !query} index={i}/>)}</div>
    {!query && <TrendingX category={category}/>}
    <div className="feed-footer"><span>YOU’RE ALL CAUGHT UP</span><b>✳</b><span>MORE STORIES COMING SOON</span></div>
  </>;
}
function Story({ id }) {
  const [article, setArticle] = useState(null); const [summary, setSummary] = useState(""); const [note, setNote] = useState(""); const [copied, setCopied] = useState(false);
  useEffect(() => { let current = true; window.scrollTo(0, 0); api(`/news/${id}`).then(a => { if (!current) return; setArticle(a); return api(`/news/${id}/summary`, { method: "POST" }).then(d => current && setSummary(d.summary)); }).catch(e => current && setNote(e.message)); return () => { current = false; }; }, [id]);
  const points = summary.split("\n").map(l => l.replace(/^\s*[-*•]\s*/, "").trim()).filter(Boolean);
  const copyLink = async () => { try { await navigator.clipboard.writeText(location.href); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch {} };
  if (!article) return <div className="loading-story">{note || "Gathering the story…"}</div>;
  return <article className="article-layout"><div className="article-topline"><a href="#/" className="back-link">← <span>Back to stories</span></a><button onClick={copyLink} className="share-button">{copied ? "✓ Copied" : "↗ Share story"}</button></div>
    <div className="article-heading"><Meta a={article}/><h1>{article.title}</h1><div className="article-byline"><span>Curated by {NAME}</span><i/><span>{ago(article.published)}</span></div></div>
    {article.image && <Photo src={article.image} className="article-hero-image"/>}
    <div className="article-body"><section className="summary-panel"><div className="summary-heading"><span className="summary-icon">✦</span><div><span className="eyebrow">THE QUICK READ</span><h2>In a nutshell</h2></div><span className="ai-tag">AI SUMMARY</span></div>
      {points.length ? <ul>{points.map((p, i) => <li key={i}><span>{String(i + 1).padStart(2, "0")}</span>{p}</li>)}</ul> : <p className="summary-loading">{note || "Putting the key points together…"}</p>}<p className="summary-disclaimer">AI-generated summary · Always refer to the original for full context.</p></section>
      <div className="source-cta"><div><span className="eyebrow">WANT THE FULL STORY?</span><h3>Go straight to the source.</h3><p>Read the original reporting and explore all the details.</p></div><a href={article.url} target="_blank" rel="noopener noreferrer" className="button-primary">Read original <span>↗</span></a></div></div>
    {article.related?.length > 0 && <section className="related-section"><div className="section-heading"><div><span className="eyebrow">KEEP EXPLORING</span><h2>Related stories</h2></div></div><div className="related-list">{article.related.map(r => <a key={r.id} href={`#/news/${r.id}`}><span>{r.title}</span><small>{r.source}</small><b>↗</b></a>)}</div></section>}
  </article>;
}
function initialDark() { try { const saved = localStorage.getItem("theme"); if (saved) return saved === "dark"; } catch {} return matchMedia("(prefers-color-scheme: dark)").matches; }
function App() {
  const [hash, setHash] = useState(location.hash); const [category, setCategory] = useState(""); const [query, setQuery] = useState(""); const [text, setText] = useState(""); const [dark, setDark] = useState(initialDark); const [mobileSearch, setMobileSearch] = useState(false);
  useEffect(() => { const change = () => setHash(location.hash); window.addEventListener("hashchange", change); return () => window.removeEventListener("hashchange", change); }, []);
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); document.documentElement.style.colorScheme = dark ? "dark" : "light"; }, [dark]);
  const toggle = () => setDark(v => { try { localStorage.setItem("theme", v ? "light" : "dark"); } catch {} return !v; });
  const goHome = () => { if (location.hash !== "#/") location.hash = "#/"; else setHash("#/"); };
  const submitSearch = e => { e.preventDefault(); setQuery(text.trim()); goHome(); };
  const id = hash.match(/^#\/news\/(\d+)$/)?.[1];
  return <div className="app-shell"><header className="site-header"><div className="header-inner">
    <a href="#/" className="brand" onClick={() => { setCategory(""); setQuery(""); setText(""); }}>kriosis<span>.</span><small>THE SIGNAL IN THE NOISE</small></a>
    <nav className="main-nav" aria-label="News categories">{TABS.map(([value, label]) => <button key={value} onClick={() => { setCategory(value); setQuery(""); setText(""); goHome(); }} className={category === value && !query ? "active" : ""}>{label}</button>)}</nav>
    <div className={`header-actions ${mobileSearch ? "search-open" : ""}`}><form className="search-form" onSubmit={submitSearch}><span>⌕</span><input type="search" value={text} placeholder="Search stories..." aria-label="Search stories" onChange={e => { setText(e.target.value); if (!e.target.value) setQuery(""); }}/><kbd>↵</kbd></form><button className="icon-button mobile-search-toggle" aria-label="Open search" onClick={() => setMobileSearch(v => !v)}>⌕</button><button className="icon-button theme-toggle" onClick={toggle} aria-label="Switch light or dark mode">{dark ? "☼" : "☾"}</button></div>
  </div></header><main className="main-content">{id ? <Story key={id} id={id}/> : <Home category={category} query={query}/>}</main>
  <footer className="site-footer"><div className="footer-brand">kriosis<span>.</span></div><p>Less noise. More knowing.</p><span>© {new Date().getFullYear()} KRIOSIS</span></footer></div>;
}
createRoot(document.getElementById("root")).render(<StrictMode><App/></StrictMode>);
