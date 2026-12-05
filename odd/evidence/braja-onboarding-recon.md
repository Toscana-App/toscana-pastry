# Recon: brajafinanzas.com/onboarding (2026-12-05)

Fuente: shell HTML `/onboarding` + bundle `index-gst7eQo2.js` (1.2MB, análisis
estático del componente `PC()` y arrays) + CSS `index-DHN2P952.css` (tokens) +
walkthrough en vivo de `/demo/onboarding` (misma UI sin API; demo con profile
ya completado → 3 pasos).

## Estructura del wizard

- Rutas: `/onboarding` (protegida) y `/demo/onboarding` (pública, `isDemo` evita APIs).
- Pasos dinámicos, uno por pantalla: `profile` (si `!profileComplete`) →
  `acquisition` (si `!acquisitionComplete`) → `brokers` → `path`.
- Layout raíz: `min-h-dvh bg-canvas`; header = logo brand mark (40px) +
  progreso (N barras `w-6 h-1.5 rounded-full`: brand si ≤ paso actual, hairline
  si no) + texto "Paso N de M"; main = columna centrada; footer (brokers y
  path) = rule superior + ghost "Seguir explorando por mi cuenta" → `/dashboard`.

## Steps

1. **profile** — "Paso N · Tu perfil" / "Contanos quién sos". Campos:
   nombre (placeholder "Ej: Gaspar"), apellido, fecha de nacimiento (input
   custom). `PATCH /api/user/profile {firstName,lastName,birthdate}`; error:
   "No pudimos guardar tu perfil. Probá de nuevo."
2. **acquisition** — "Paso N · Cómo nos conociste" / "¿Cómo llegaste a
   Braja?" / "Una sola respuesta. Nos ayuda a saber dónde enfocarnos."
   Radio-cards: social "Redes sociales", friend "Me lo recomendó un amigo",
   tv "Anuncio en TV", ai "Me lo recomendó una IA", other "Otro".
   - social → chips de canal inline: LinkedIn, X / Twitter, Instagram, TikTok.
   - other → input "¿Dónde lo viste?" placeholder "Ej: YouTube, radio, podcast…".
   `POST /api/onboarding/acquisition {source, channel, note}`; error:
   "No pudimos guardar tu respuesta. Probá de nuevo."
3. **brokers** — "Paso N · Tus brokers" / "¿Dónde tenés tu dinero?" /
   "Elegí los brokers que usás. Consolidamos todo en un solo portfolio. Los
   marcados Integrado se importan en segundos." Grid de cards multi-select
   (15 brokers + "Otro"); card = badge "Integrado" (brand) + icono + nombre +
   categoría; seleccionada = borde brand + wash brand 6% + check-circle
   arriba-izq; hover -translate-y-0.5; stagger 35ms. "Otro" = borde dashed +
   input "¿Qué broker usás? Ej: Bull Market, Revolut…". Línea `aria-live`:
   "Seleccioná al menos un broker para continuar" / "N broker(s) seleccionado(s)".
   `POST /api/onboarding/broker-selections`.
4. **path** — "Paso N · Cargar datos" / "¿Cómo querés empezar?" / "Elegí una
   forma de traer tu historial. Podés combinar varias más tarde." 3 rows
   (icono 48px + título + descripción + flecha): file "Importar un archivo"
   ("Subí el export de tu broker (CSV, XLSX, PDF). Lo detectamos y
   reconciliamos automáticamente." → `/imports?tab=imports[&broker=X]`);
   manual "Cargar movimientos a mano" ("Ingresá tus compras, ventas y flujos
   uno por uno. Ideal si no tenés un archivo a mano." →
   `/imports?tab=movements&openAdd=true`); ai "Importar con el agente AI"
   (badge "Beta", "Dejá que la IA lea documentos que ningún parser reconoce.
   Requiere tu consentimiento explícito." → `/imports?tab=imports&ai=true`).
   Ghost "Volver a brokers".

Brokers soportados: Cocos Capital, Balanz, IOL, Binance, Charles Schwab,
Wallbit (Integrado) + PPI, Bull Market, Interactive Brokers, eToro, Inviu,
IEB, LBO, Cohen, Nexo.

## Tokens (app.css, modo light "verde" default)

- canvas `--bg` #fff; bg-subtle #eff3f0; surface #fff / surface-2 #f7faf8.
- ink: #0b1512 / ink-2 #566862 / ink-3 #90a099.
- hairline #e2e9e5 / hairline-2 #cfdad4.
- brand (verde): #066130 (text/solid), hover #063930, soft #2888601f, ring
  #288860; loss #c24031; gain #0e7c56; warn #b8772e.
- Fuentes: Inter (display + sans), JetBrains Mono.
- Motion: ease-out cubic-bezier(.22,1,.36,1); dur fast .15s / normal .22s;
  anims fade-slide-up, fade-in, scale-in; stagger 35ms (brokers) / 60ms (path).
- Glow de página: `radial-gradient(60% 45% at 50% 0%, var(--brand-soft),
  transparent 70%)` a 60% opacity sobre el canvas.
- CTA: rounded-full, px-7 py-3, text-sm font-bold, bg brand + texto canvas,
  hover brightness-105, active scale .98.
- Eyebrow: text-xs font-bold uppercase tracking-[0.18em] text-brand.
- H1: font-display clamp(1.5rem→2.5rem) font-bold, tracking -0.02em.
- Options: rounded-xl, border hairline-2, bg-surface; selected border-gold +
  bg-gold/6% + ring-1 ring-gold; icon box rounded-lg bg-gold/10.

## Notas

- `robots.txt` disallowea `/onboarding` (crawler), no afecta al walkthrough.
- Anti-FOUC de tema: `localStorage "braja-theme"` (default light) en el shell.
- Screenshots: `braja-onboarding-step1.png` (paso acquisition, opción
  "Redes sociales" + chip LinkedIn seleccionados).
