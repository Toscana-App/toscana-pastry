export function composeBirthdate(
  day: number | null,
  month: number | null,
  year: number | null,
): string | null {
  if (day === null || month === null || year === null) return null;
  if (!Number.isInteger(day) || !Number.isInteger(month) || !Number.isInteger(year)) {
    return null;
  }
  if (month < 1 || month > 12) return null;
  if (day < 1 || day > 31) return null;
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(year)}-${pad(month)}-${pad(day)}`;
}

export function isCalendarValid(iso: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  );
}

const MIN_PHONE_DIGITS = 8;

export function normalizePhone(value: string): string {
  // Formato doméstico: código de área + número, sin 0 ni 15.
  let digits = value.replace(/\D/g, "");
  if (digits.startsWith("0054")) {
    digits = digits.slice(4);
  } else if (digits.startsWith("54") && digits.length > MIN_PHONE_DIGITS + 2) {
    digits = digits.slice(2);
  }
  digits = digits.replace(/^0/, "");
  for (const areaLen of [4, 3, 2]) {
    if (digits.length > areaLen + 2 && digits.slice(areaLen, areaLen + 2) === "15") {
      const candidate = digits.slice(0, areaLen) + digits.slice(areaLen + 2);
      if (candidate.length >= MIN_PHONE_DIGITS) return candidate;
    }
  }
  return digits;
}

export function isValidPhone(value: string): boolean {
  const digits = normalizePhone(value);
  return digits.length >= 8 && digits.length <= 15;
}