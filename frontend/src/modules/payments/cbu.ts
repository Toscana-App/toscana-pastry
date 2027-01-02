const CBU_LENGTH = 22;
const BANK_BLOCK_WEIGHTS = [7, 1, 3, 9, 7, 1, 3] as const;
const ACCOUNT_BLOCK_WEIGHTS = [3, 9, 7, 1, 3, 9, 7, 1, 3, 9, 7, 1, 3] as const;

function checkDigit(digits: string, weights: readonly number[]): number {
  const sum = weights.reduce((acc, weight, index) => acc + weight * Number(digits[index]), 0);
  return (10 - (sum % 10)) % 10;
}

/**
 * True for a CBU or CVU of 22 digits whose two check digits match (BCRA
 * algorithm). Mirrors the backend's `domain/bank_account.py`, which stays the
 * authority.
 */
export function isValidCbu(value: string): boolean {
  if (value.length !== CBU_LENGTH || !/^\d+$/.test(value)) return false;
  const bankBlock = value.slice(0, 8);
  const accountBlock = value.slice(8);
  return (
    checkDigit(bankBlock, BANK_BLOCK_WEIGHTS) === Number(bankBlock[7]) &&
    checkDigit(accountBlock, ACCOUNT_BLOCK_WEIGHTS) === Number(accountBlock[13])
  );
}
