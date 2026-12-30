import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem('token') || '');
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [url, setUrl] = useState('');
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!token);
  const [error, setError] = useState('');
  function logout() { sessionStorage.removeItem('token'); setToken(''); setUser(null); setItems([]); setError(''); setPassword(''); }
  async function request(path, options = {}) {
    const response = await fetch(API + path, {...options, headers: {'Content-Type': 'application/json', ...(token ? {Authorization: `Bearer ${token}`} : {}), ...options.headers}});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      if (response.status === 401 && token) logout();
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check your inputs and try again.');
    }
    return response.json();
  }
  useEffect(() => {
    if (!token) {setLoading(false); return;}
    let active = true;
    setLoading(true);
    Promise.all([request('/api/auth/me'), request('/api/previews')]).then(([account, saved]) => {if(active) {setUser(account); setItems(saved);}}).catch(err => {if(active) setError(err.message);}).finally(() => {if(active) setLoading(false);});
    return () => {active = false;};
  }, [token]);
  async function authenticate(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      const result = await request(`/api/auth/${mode}`, {method:'POST', body:JSON.stringify({email,password})});
      sessionStorage.setItem('token', result.access_token); setUser(result.user); setToken(result.access_token); setPassword('');
    } catch(err) {setError(err.message === 'Failed to fetch' ? 'Cannot connect to the API. Check that the backend is running.' : err.message);} finally {setBusy(false);}
  }
  async function generate(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {const preview = await request('/api/previews', {method:'POST', body:JSON.stringify({url})}); setItems(old => [preview,...old]); setUrl('');}
    catch(err) {setError(err.message === 'Failed to fetch' ? 'Connection lost. Please check the backend and try again.' : err.message);} finally {setBusy(false);}
  }
  return <><header><a className="brand" href="/">▣ <span>frame<span className="brand-dot">.</span></span></a><span className="header-note">Your web, at a glance</span>{token && <div className="account"><span>{user?.email}</span><button className="secondary" onClick={logout}>Log out</button></div>}</header>
    <main>{!token ? <div className="auth-layout"><section className="intro"><span className="eyebrow">A SMALL TOOL. A CLEARER VIEW.</span><h1>Save a view.<br/>Keep the context.</h1><p>Turn website links into visual snapshots.<br/>A simple, private collection you can come back to.</p><div className="feature"><span>01</span> Capture a real website preview</div><div className="feature"><span>02</span> Keep your links in one place</div><div className="feature"><span>03</span> Pick up where you left off</div></section><section className="auth panel"><span className="eyebrow">WELCOME TO FRAME</span><h2>{mode === 'login' ? 'Good to see you again' : 'Create your account'}</h2><p>{mode === 'login' ? 'Log in to your personal preview library.' : 'Your first snapshot is just a moment away.'}</p><form onSubmit={authenticate}><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" required maxLength={254} placeholder="you@example.com" value={email} onChange={e => setEmail(e.target.value)}/><label htmlFor="password">Password</label><input id="password" type="password" required minLength={10} maxLength={128} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} placeholder="At least 10 characters" value={password} onChange={e => setPassword(e.target.value)}/>{error && <div role="alert" className="error">{error}</div>}<button disabled={busy} type="submit">{busy ? 'Please wait…' : mode === 'login' ? 'Log in →' : 'Create account →'}</button></form><p className="switch">{mode === 'login' ? 'New to Frame?' : 'Already have an account?'} <button onClick={() => {setMode(mode === 'login' ? 'signup' : 'login'); setError('');}}>{mode === 'login' ? 'Create an account' : 'Log in'}</button></p></section></div> : <><section className="dashboard-heading"><span className="eyebrow">YOUR PERSONAL WORKSPACE</span><h1>A little perspective<br className="mobile-break"/> on every link.</h1><p>Capture a website. Save the moment. Come back anytime.</p></section><section className="panel capture"><form onSubmit={generate}><label htmlFor="url">Website URL</label><div className="url-row"><input id="url" type="url" placeholder="https://example.com" required maxLength={2048} value={url} onChange={e => setUrl(e.target.value)} disabled={busy}/><button disabled={busy || loading}>{busy ? 'Capturing…' : 'Generate preview ↗'}</button></div><p className="hint">Public websites only · Real browser screenshots · Saved just for you</p></form>{busy && <p role="status" className="status">Opening the website and capturing your preview. This can take up to a minute.</p>}{error && <div className="error" role="alert">{error}</div>}</section><section className="library"><div className="section-title"><h2>Saved previews <span className="count">{items.length}</span></h2><span>YOUR VISUAL BOOKMARKS</span></div>{loading ? <p role="status">Loading your library…</p> : items.length ? <div className="grid">{items.map(item => <Preview key={item.id} item={item} token={token} onUnauthorized={logout}/>)}</div> : <div className="empty"><div className="empty-icon">▧</div><h3>Your collection starts here</h3><p>Paste a website URL above to save your first preview.</p></div>}</section></>}</main><footer><span>FRAME / URL PREVIEW</span><span>Made for a clearer view.</span></footer></>;
}
function Preview({item,token,onUnauthorized}) {
  const [image,setImage] = useState(''); const [failed,setFailed] = useState(false);
  useEffect(() => {let active=true; let objectUrl; const controller = new AbortController(); fetch(`${API}/api/previews/${item.id}/image`,{headers:{Authorization:`Bearer ${token}`},signal:controller.signal}).then(r => {if(r.status === 401) onUnauthorized(); if(!r.ok) throw Error(); return r.blob();}).then(blob => {objectUrl=URL.createObjectURL(blob); if(active) setImage(objectUrl);}).catch(err => {if(active && err.name !== 'AbortError') setFailed(true);}); return () => {active=false; controller.abort(); if(objectUrl) URL.revokeObjectURL(objectUrl);};}, [item.id, token]);
  return <article className="preview"><a href={item.url} target="_blank" rel="noopener noreferrer" className="image-wrap" aria-label={`Open ${item.url}`}>{image ? <img src={image} alt={`Website screenshot of ${item.url}`}/> : <span>{failed ? 'Screenshot could not be loaded. Refresh to retry.' : 'Loading screenshot…'}</span>}</a><div className="card-body"><a href={item.url} target="_blank" rel="noopener noreferrer" title={item.url}>{new URL(item.url).hostname} <span>↗</span></a><p className="saved-url" title={item.url}>{item.url}</p><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString(undefined, {dateStyle:'medium',timeStyle:'short'})}</time></div></article>;
}
createRoot(document.getElementById('root')).render(<App/>);
