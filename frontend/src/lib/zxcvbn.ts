import { ZxcvbnFactory } from "@zxcvbn-ts/core";
import type { OptionsType, ZxcvbnResult } from "@zxcvbn-ts/core";
import * as zxcvbnCommonPackage from "@zxcvbn-ts/language-common";
import * as zxcvbnEsPackage from "@zxcvbn-ts/language-es-es";

/**
 * Instancia única de zxcvbn (lazy) para validar la fortaleza de contraseñas.
 *
 * Spec: odd/tasks/password-strength-zxcvbn.md
 * - language-common es peer obligatorio (passwords comunes, diceware, grafos).
 * - language-es-es: diccionario en español + feedback en español (translations).
 * - userInputs con palabras de la marca: passwords derivados de "Toscana"
 *   se penalizan como patrón (spec D3).
 * - useLevenshteinDistance: penaliza mutaciones tipo "p4ssw0rd!".
 *
 * Nota de carga: este módulo carga diccionarios grandes. Los forms lo
 * importan vía `next/dynamic` (ssr: false) para que no entre en el bundle
 * inicial de la app (spec D5).
 */

let zxcvbnInstance: ZxcvbnFactory | null = null;

export function getZxcvbn(): ZxcvbnFactory {
  if (!zxcvbnInstance) {
    const options: OptionsType = {
      translations: zxcvbnEsPackage.translations,
      graphs: zxcvbnCommonPackage.adjacencyGraphs,
      dictionary: {
        ...zxcvbnCommonPackage.dictionary,
        ...zxcvbnEsPackage.dictionary,
        userInputs: ["Pastelería Toscana", "toscana"],
      },
      useLevenshteinDistance: true,
    };
    zxcvbnInstance = new ZxcvbnFactory(options);
  }
  return zxcvbnInstance;
}

/**
 * Gate del cliente (spec D1): score mínimo para habilitar el submit.
 * El servidor impone el piso 2; el cliente (con diccionario español) exige 3,
 * de modo que nunca hay "pasó el meter y el servidor la rechaza".
 */
export const MIN_CLIENT_SCORE = 3;

export interface PasswordStrengthResult {
  score: number; // 0..4
  warning: string | null;
  suggestions: string[];
  crackTimeDisplay: string;
}

/**
 * Evalúa la fortaleza de `password` con el contexto de identidad del usuario
 * (email, nombre): una contraseña derivada de esos datos se penaliza.
 */
export function checkPasswordStrength(
  password: string,
  identityInputs: string[] = [],
): PasswordStrengthResult {
  const result: ZxcvbnResult = getZxcvbn().check(
    password,
    identityInputs.filter((input) => input.trim().length > 0),
  );
  return {
    score: result.score,
    warning: result.feedback.warning,
    suggestions: result.feedback.suggestions,
    crackTimeDisplay: result.crackTimes.offlineFastHashingXPerSecond.display,
  };
}
