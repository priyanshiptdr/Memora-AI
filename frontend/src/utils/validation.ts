export interface PasswordCheckItem {
  id: string;
  label: string;
  passed: boolean;
}

const USERNAME_REGEX = /^[a-zA-Z0-9_-]{3,30}$/;
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const SPECIAL_CHAR_REGEX = /[!@#$%^&*(),.?":{}|<>_\-+=[\]\\/~`;']/;

export function validateUsername(username: string): string | null {
  const trimmed = username.trim();
  if (!trimmed) return "Username is required.";
  if (!USERNAME_REGEX.test(trimmed)) {
    return "Username must be 3-30 characters using letters, numbers, underscores, or hyphens.";
  }
  return null;
}

export function validateEmail(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) return "Email is required.";
  if (!EMAIL_REGEX.test(trimmed)) return "Enter a valid email address.";
  return null;
}

export function getPasswordChecks(password: string): PasswordCheckItem[] {
  return [
    { id: "length", label: "At least 8 characters", passed: password.length >= 8 && password.length <= 128 },
    { id: "upper", label: "One uppercase letter (A-Z)", passed: /[A-Z]/.test(password) },
    { id: "lower", label: "One lowercase letter (a-z)", passed: /[a-z]/.test(password) },
    { id: "digit", label: "One number (0-9)", passed: /\d/.test(password) },
    { id: "special", label: "One special character (!@#$...)", passed: SPECIAL_CHAR_REGEX.test(password) },
    { id: "nospace", label: "No spaces", passed: password.length > 0 && !/\s/.test(password) },
  ];
}

export function validatePasswordStrength(password: string): string | null {
  if (!password) return "Password is required.";
  const checks = getPasswordChecks(password);
  const failed = checks.find((item) => !item.passed);
  if (failed) {
    return `Password requirement not met: ${failed.label.toLowerCase()}.`;
  }
  return null;
}
