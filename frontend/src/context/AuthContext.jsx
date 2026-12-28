import { useState } from "react";
import { AuthContext } from "./authContext";

const STORAGE_KEY = "smart_label_auth_session";
const DEFAULT_ROLE = "Inspector";

function makeInitials(name, email) {
  const source = (name || email || "SL").trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

// Names given at sign-up, so a later sign-in with the same email shows the same name
const NAMES_KEY = "smart_label_auth_names";

function readNames() {
  try {
    return JSON.parse(window.localStorage.getItem(NAMES_KEY) || "{}");
  } catch {
    return {};
  }
}

function readStoredSession() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && parsed.email ? { ...parsed, role: DEFAULT_ROLE } : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readStoredSession);

  const persistUser = (nextUser) => {
    setUser(nextUser);
    try {
      if (nextUser) {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextUser));
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Ignore storage quota / privacy mode errors
    }
  };

  const signIn = ({ email, remember = true }) => {
    const cleanEmail = email.trim();
    const displayName = readNames()[cleanEmail.toLowerCase()] || cleanEmail.split("@")[0].replace(/[._-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    const next = {
      name: displayName || "Smart Label Inspector",
      email: cleanEmail,
      role: DEFAULT_ROLE,
      isGuest: false,
      remember,
      initials: makeInitials(displayName, cleanEmail),
      provider: "password",
    };
    persistUser(next);
    return next;
  };

  const createAccount = ({ fullName, email, remember = true }) => {
    const cleanName = fullName.trim();
    const cleanEmail = email.trim();
    try {
      const names = { ...readNames(), [cleanEmail.toLowerCase()]: cleanName };
      window.localStorage.setItem(NAMES_KEY, JSON.stringify(names));
    } catch {
      // Storage unavailable
    }
    const next = {
      name: cleanName,
      email: cleanEmail,
      role: DEFAULT_ROLE,
      isGuest: false,
      remember,
      initials: makeInitials(cleanName, cleanEmail),
      provider: "password",
    };
    persistUser(next);
    return next;
  };

  const continueAsGuest = () => {
    const next = {
      name: "Guest Demo",
      email: "guest@smartlabel.local",
      role: DEFAULT_ROLE,
      isGuest: true,
      remember: true,
      initials: "GD",
      provider: "guest",
    };
    persistUser(next);
    return next;
  };

  const signInWithPlaceholder = (providerName, emailHint = "") => {
    const cleanEmail = emailHint.trim() || `${providerName.toLowerCase().replace(/\s+/g, ".")}@smartlabel.demo`;
    const label = providerName === "Google" ? "Google Inspector" : "Magic Link Inspector";
    const next = {
      name: label,
      email: cleanEmail,
      role: DEFAULT_ROLE,
      isGuest: false,
      remember: true,
      initials: makeInitials(label, cleanEmail),
      provider: providerName.toLowerCase(),
    };
    persistUser(next);
    return next;
  };

  const signOut = () => {
    persistUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: Boolean(user),
        signIn,
        createAccount,
        continueAsGuest,
        signInWithPlaceholder,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
