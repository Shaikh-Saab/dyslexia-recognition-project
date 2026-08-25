// One point each for length >= 8, length >= 12, mixed case, and a digit or
// symbol. Max 4. The request-access form requires 3 to proceed.
export function scorePassword(password: string): number {
  let score = 0;
  if (password.length >= 8) score++;
  if (password.length >= 12) score++;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++;
  if (/[0-9]/.test(password) || /[^A-Za-z0-9]/.test(password)) score++;
  return score;
}
