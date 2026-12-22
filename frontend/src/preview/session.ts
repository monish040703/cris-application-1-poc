// Public fictional identities. This module is used only by the preview entry.
const accounts = {
  md1: "md",
  md2: "md2",
  accountant: "accounts",
  designer: "designer",
  production: "production",
  procurement: "procurement",
  fitter1: "team-a",
  fitter2: "team-b",
  fitter3: "team-c",
  qc: "qc",
} as const;

const sessionKey = "cris-client-preview-employee";

export interface PreviewSessionProvider {
  currentEmployee(): string | null;
  signIn(username: string, password: string, isActive: (id: string) => boolean): string | null;
  signOut(): void;
}

export function previewSession(storage: Storage): PreviewSessionProvider {
  return {
    currentEmployee() {
      const id = storage.getItem(sessionKey);
      return Object.values(accounts).some((employee) => employee === id) ? id : null;
    },
    signIn(username, password, isActive) {
      const key = username.trim().toLowerCase();
      if (!Object.hasOwn(accounts, key) || password !== "CRISdemo!2026") return null;
      const id = accounts[key as keyof typeof accounts];
      if (!isActive(id)) return null;
      storage.setItem(sessionKey, id);
      return id;
    },
    signOut() {
      storage.removeItem(sessionKey);
    },
  };
}
