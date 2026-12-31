const ACCESS_KEY = "memora_access_token";
const REFRESH_KEY = "memora_refresh_token";
const REMEMBER_KEY = "memora_remember_me";

function getActiveStorage(rememberMe?: boolean): Storage {
  if (rememberMe !== undefined) {
    return rememberMe ? window.localStorage : window.sessionStorage;
  }
  const remembered = window.localStorage.getItem(REMEMBER_KEY) === "true";
  if (remembered || window.localStorage.getItem(REFRESH_KEY)) {
    return window.localStorage;
  }
  return window.sessionStorage;
}

export const tokenStorage = {
  getAccessToken(): string | null {
    return (
      window.localStorage.getItem(ACCESS_KEY) ??
      window.sessionStorage.getItem(ACCESS_KEY)
    );
  },

  getRefreshToken(): string | null {
    return (
      window.localStorage.getItem(REFRESH_KEY) ??
      window.sessionStorage.getItem(REFRESH_KEY)
    );
  },

  isRemembered(): boolean {
    return window.localStorage.getItem(REMEMBER_KEY) === "true";
  },

  setTokens(accessToken: string, refreshToken: string, rememberMe?: boolean): void {
    const shouldRemember = rememberMe ?? this.isRemembered();
    this.clearTokens();

    if (shouldRemember) {
      window.localStorage.setItem(REMEMBER_KEY, "true");
    } else {
      window.localStorage.removeItem(REMEMBER_KEY);
    }

    const storage = getActiveStorage(shouldRemember);
    storage.setItem(ACCESS_KEY, accessToken);
    storage.setItem(REFRESH_KEY, refreshToken);
  },

  clearTokens(): void {
    window.localStorage.removeItem(ACCESS_KEY);
    window.localStorage.removeItem(REFRESH_KEY);
    window.localStorage.removeItem(REMEMBER_KEY);
    window.sessionStorage.removeItem(ACCESS_KEY);
    window.sessionStorage.removeItem(REFRESH_KEY);
  },
};
