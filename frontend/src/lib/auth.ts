const USER_KEY = "codesense_user";
const OAUTH_ERROR_KEY = "codesense_oauth_error";

export function getStoredUser(): string | null {
  try {
    return localStorage.getItem(USER_KEY);
  } catch {
    return null;
  }
}

export function setOAuthError(message: string | null): void {
  try {
    if (message) sessionStorage.setItem(OAUTH_ERROR_KEY, message);
    else sessionStorage.removeItem(OAUTH_ERROR_KEY);
  } catch {
    // Ignore blocked storage.
  }
}

export function takeOAuthError(): string | null {
  try {
    const message = sessionStorage.getItem(OAUTH_ERROR_KEY);
    sessionStorage.removeItem(OAUTH_ERROR_KEY);
    return message;
  } catch {
    return null;
  }
}

export function setStoredUser(user: string | null): void {
  try {
    if (user) {
      localStorage.setItem(USER_KEY, user);
    } else {
      localStorage.removeItem(USER_KEY);
    }
  } catch {
    // Ignore blocked storage.
  }
}
