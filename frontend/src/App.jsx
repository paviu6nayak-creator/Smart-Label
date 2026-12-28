import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  ScanBarcode,
  ShieldCheck,
  Leaf,
  FileCheck,
  Activity,
  ArrowRight,
  X,
  Languages,
  User
} from "lucide-react";

import FlowLines from "./components/FlowLines";
import LabelUpload from "./components/LabelUpload";
import { LANGUAGES, LanguageContext, savedLanguage, saveLanguage, translator } from "./i18n";
import "./App.css";

const NAV = [
  ["home", "Dashboard"],
  ["scan", "Scan & Analyze"],
  ["results", "Verification"],
];

// The signed-in user shown on the profile page
const USER = {
  name: "Keerthan-KS",
  email: "keerthankrishnasherigar@gmail.com",
};

function App() {
  const [language, setLanguage] = useState(savedLanguage);
  const t = translator(language);
  const changeLanguage = (code) => {
    saveLanguage(code);
    setLanguage(code);
  };
  const [message, setMessage] = useState("");
  const [hasResult, setHasResult] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [isLoggedIn, setIsLoggedIn] = useState(true);
  const [showProfile, setShowProfile] = useState(false);
  const [currentLink, setActiveLink] = useState("home");
  // Verification only exists once a label has been analyzed
  const links = NAV.filter(([id]) => id !== "results" || hasResult);
  const activeLink = links.some(([id]) => id === currentLink) ? currentLink : "scan";
  const [pill, setPill] = useState({ width: 0, left: 0 });
  const navRef = useRef(null);

  // Slide the highlight under the current link
  useLayoutEffect(() => {
    const place = () => {
      const link = navRef.current.querySelector(".active");
      setPill({ width: link.offsetWidth, left: link.offsetLeft, top: link.offsetTop });
    };
    place();
    const observer = new ResizeObserver(place);
    navRef.current.querySelectorAll("a").forEach((link) => observer.observe(link));
    return () => observer.disconnect();
  }, [activeLink, hasResult, showProfile]);

  // Follow the reader down the page
  useEffect(() => {
    const spy = () => {
      const passed = NAV.filter(([id]) => {
        const target = document.getElementById(id);
        return target && target.getBoundingClientRect().top < 200;
      });
      setActiveLink(passed.length ? passed[passed.length - 1][0] : "home");
    };
    window.addEventListener("scroll", spy, { passive: true });
    return () => window.removeEventListener("scroll", spy);
  }, []);

  const goTo = (event, id) => {
    setShowProfile(false);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!document.startViewTransition || still) return; // the link scrolls normally
    event.preventDefault();
    document.startViewTransition(() => {
      flushSync(() => {
        setActiveLink(id);
        setShowProfile(false);
      });
      document.getElementById(id)?.scrollIntoView({ behavior: "instant" });
      window.history.replaceState(null, "", `#${id}`);
    });
  };

  // Opening Profile shows the profile page, but only while logged in
  const openProfile = () => {
    setProfileOpen(false);
    if (!isLoggedIn) return;
    setShowProfile(true);
    window.scrollTo({ top: 0 });
  };

  const logOut = () => {
    setProfileOpen(false);
    setIsLoggedIn(false);
    setShowProfile(false);
    setMessage(t("Logged out."));
  };

  const logIn = () => {
    setProfileOpen(false);
    setIsLoggedIn(true);
    setMessage(t("Logged in."));
  };

  return (
    <LanguageContext.Provider value={language}>
    <div className="app">

      <header className="header">
        <a className="brand" href="#home" onClick={(e) => goTo(e, "home")}>
          <Leaf size={32} />
          Smart Product Verification System
        </a>

        <nav className="navigation" ref={navRef}>
          <span className="nav-pill" style={{ width: pill.width, transform: `translate(${pill.left}px, ${pill.top || 0}px)` }} />
          {links.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              className={`nav-item ${activeLink === id ? "active" : ""}`}
              aria-current={activeLink === id ? "location" : undefined}
              onClick={(e) => goTo(e, id)}
            >
              {t(label)}
            </a>
          ))}
        </nav>

        <div className="header-tools">
          <label className="language-picker">
            <span className="visually-hidden">{t("Language")}</span>
            <select value={language} onChange={(e) => changeLanguage(e.target.value)}>
              {LANGUAGES.map(([code, name]) => (
                <option key={code} value={code}>{name}</option>
              ))}
            </select>
          </label>

          <div className="profile-menu">
            <button
              type="button"
              className="profile-button"
              aria-haspopup="menu"
              aria-expanded={profileOpen}
              onClick={() => setProfileOpen((open) => !open)}
            >
              <User size={18} />
              <span>{t("Profile")}</span>
            </button>
            {profileOpen && (
              <div className="profile-dropdown" role="menu">
                {isLoggedIn ? (
                  <>
                    <button type="button" role="menuitem" onClick={openProfile}>
                      {t("Profile")}
                    </button>
                    <button type="button" role="menuitem" onClick={logOut}>
                      {t("Log out")}
                    </button>
                  </>
                ) : (
                  <button type="button" role="menuitem" onClick={logIn}>
                    {t("Log in")}
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="main-content" id="home">
        <FlowLines />

        {showProfile && isLoggedIn ? (
          <section className="section profile-page">
            <div className="section-heading">
              <div>
                <h2>{t("Profile")}</h2>
              </div>
            </div>

            <div className="profile-card">
              <div className="profile-avatar">
                <User size={40} />
              </div>
              <h3>{USER.name}</h3>
              <p>{USER.email}</p>
              <div className="profile-actions">
                <button type="button" className="primary-button" onClick={logOut}>
                  {t("Log out")}
                </button>
                <button type="button" className="profile-button" onClick={() => setShowProfile(false)}>
                  {t("Back to home")}
                </button>
              </div>
            </div>
          </section>
        ) : (
        <>

        {/* HERO SECTION */}

        <section className="hero">

          <h1>
            {t("Know What's")} {t("Inside.")}
          </h1>

          <p>{t("Scan barcodes and analyze product labels with intelligent AI technology.")}</p>

          <a href="#scan" className="hero-button" onClick={(e) => goTo(e, "scan")}>
            {t("Get Started")}
            <ArrowRight size={16} />
          </a>

        </section>

        {/* STATS */}

        <section className="stats-grid">

          <div className="stat-card">
            <ScanBarcode size={32} />

            <div>
              <h3>{t("Barcode")}</h3>
              <p>{t("Product Identification")}</p>
            </div>
          </div>

          <div className="stat-card">
            <ShieldCheck size={32} />

            <div>
              <h3>{t("AI Verification")}</h3>
              <p>{t("Claim Consistency")}</p>
            </div>
          </div>

          <div className="stat-card">
            <Languages size={32} />

            <div>
              <h3>{t("Multilingual")}</h3>
              <p>{t("Works Across Languages")}</p>
            </div>
          </div>

        </section>

        {/* ONE FLOW: upload label photos for analysis */}

        <section className="section" id="scan">

          <div className="section-heading">
            <div>
              <h2>{t("Scan & Analyze Food Label")}</h2>
              <p>{t("Upload photos of the same product for verification.")}</p>
            </div>
          </div>

          <div className="scan-analyze-flow">
            <div className="scan-step">
              <h3>{t("Analyze label photos")}</h3>
              <LabelUpload onMessage={setMessage} onResult={setHasResult} />
            </div>
          </div>

        </section>

        {/* FEATURES */}

        <section className="section">

          <div className="section-heading">
            <div>
              <h2>{t("Smart Verification")}</h2>
            </div>
          </div>

          <div className="features-grid">

            <div className="feature-card">
              <ShieldCheck size={27} />
              <h3>{t("Label Verification")}</h3>
              <p>
                {t("Check product information and label claim consistency.")}
              </p>
            </div>

            <div className="feature-card">
              <Activity size={27} />
              <h3>{t("Nutrition Analysis")}</h3>
              <p>
                {t("Understand nutritional values and food composition.")}
              </p>
            </div>

            <div className="feature-card">
              <FileCheck size={27} />
              <h3>{t("Detailed Reports")}</h3>
              <p>
                {t("View product verification and analysis reports.")}
              </p>
            </div>

          </div>

        </section>

        {/* MESSAGE */}

        {message && (
          <div className="message-box" role="alert">
            <span>{t(message)}</span>

            <button aria-label="Dismiss message" onClick={() => setMessage("")}>
              <X size={16} />
            </button>
          </div>
        )}

        <footer className="footer">
          <p>
            <strong>{t("Stay Safe.")}</strong> {t("Make informed choices with AI-powered label intelligence.")}
          </p>
          <p>© 2026 Smart Product Verification System.</p>
        </footer>

        </>
        )}

      </main>

    </div>
    </LanguageContext.Provider>
  );
}

export default App;
