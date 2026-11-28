import { useEffect, useState } from 'react';
import Interview from './screens/Interview.jsx';
import Report from './screens/Report.jsx';
import Lender from './screens/Lender.jsx';
import { api } from './lib/api.js';
import { setMuted, setEngines } from './lib/speech.js';

const readHash = () => window.location.hash.replace(/^#/, '') || '/';

export default function App() {
  const [route, setRoute] = useState(readHash());
  const [lang, setLang] = useState(() => {
    try { return localStorage.getItem('saakh-lang') || 'hi'; } catch { return 'hi'; }
  });
  const [mute, setMute] = useState(false);
  const [config, setConfig] = useState(null);

  useEffect(() => {
    const on = () => setRoute(readHash());
    window.addEventListener('hashchange', on);
    api.config()
      .then((c) => { setEngines(c); setConfig(c); })
      .catch(() => setConfig({ ai: 'unavailable', stt: 'browser', tts: 'browser' }));
    return () => window.removeEventListener('hashchange', on);
  }, []);

  useEffect(() => { try { localStorage.setItem('saakh-lang', lang); } catch { /* private mode */ } }, [lang]);
  useEffect(() => { setMuted(mute); }, [mute]);

  const report = route.match(/^\/report\/([\w-]+)/);
  const isLender = route.startsWith('/lender') || report;

  return (
    <div className={`app ${isLender ? 'paper' : ''}`}>
      <header className="top no-print">
        <a className="brand" href="#/">
          <span className="mark">साख</span>
          <span className="word">Saakh</span>
        </a>
        <nav>
          {!isLender && (
            <>
              <div className="seg" role="group" aria-label="Language">
                <button className={lang === 'hi' ? 'on' : ''} onClick={() => setLang('hi')}>हिंदी</button>
                <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>English</button>
              </div>
              <button className="icon" onClick={() => setMute(!mute)} aria-label={mute ? 'Unmute' : 'Mute'}>{mute ? '🔇' : '🔊'}</button>
            </>
          )}
          {isLender ? <a href="#/">Borrower app</a> : <a href="#/lender">Lender view →</a>}
        </nav>
      </header>
      <main>
        {report ? <Report id={report[1]} /> : isLender ? <Lender /> : <Interview key={lang} lang={lang} config={config} />}
      </main>
    </div>
  );
}
