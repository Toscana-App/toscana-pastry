import { describe, expect, it, vi, beforeEach } from "vitest"
import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { axe } from "jest-axe"
import { renderWithProviders } from "@/test-utils"
import { ProductsCatalog } from "./ProductsCatalog"

const auth = vi.hoisted(() => ({ role: "admin" }))
const store = vi.hoisted(() => ({ list: vi.fn() }))
const pricing = vi.hoisted(() => ({ csv: vi.fn(), pdf: vi.fn() }))
const analytics = vi.hoisted(() => ({ trackEvent: vi.fn() }))
const nav = vi.hoisted(() => ({ search: "", replace: vi.fn() }))

vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { role: auth.role } }) }))
vi.mock("@/services/storeService", () => ({
  fetchStoreList: store.list,
}))
vi.mock("@/lib/analytics", () => ({ trackEvent: analytics.trackEvent }))
vi.mock("@/services/pricingService", () => ({
  downloadPricelistCSV: pricing.csv,
  downloadPricelistPDF: pricing.pdf,
}))
vi.mock("@/services/cartService", () => ({ addCartItem: vi.fn() }))
vi.mock("@/modules/storefront/service", () => ({
  fetchAllergenNotice: vi.fn(async () => "Puede contener trazas de todo."),
}))
vi.mock("goey-toast", () => ({ gooeyToast: { success: vi.fn(), error: vi.fn() } }))
vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: nav.replace, back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(nav.search),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))

const BLUR = "data:image/webp;base64,UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD"

const ROW = {
  id: "p1",
  name: "Torta de chocolate",
  category: "Tortas",
  description: "",
  image_url: null,
  image_placeholder: null,
  price: "17500",
  price_per_serving: "1458.33",
  complete: true,
  tags: [],
}

describe("ProductsCatalog (contrato de tienda T3)", () => {
  beforeEach(() => {
    auth.role = "customer"
    store.list.mockReset()
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [ROW],
      total: 1,
      categories: ["Tortas"],
    })
    pricing.csv.mockReset()
    pricing.pdf.mockReset()
    pricing.csv.mockResolvedValue(undefined)
    pricing.pdf.mockResolvedValue(undefined)
    analytics.trackEvent.mockClear()
    nav.search = ""
    nav.replace.mockReset()
  })

  it("renderiza categoría y precio (sin unidad ni tags) para el rol portal", async () => {
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.getByText("Tortas")).toBeInTheDocument()
    expect(screen.getByText(/17.500/)).toBeInTheDocument()
    expect(screen.getByText(/1.458,33/)).toBeInTheDocument()
    expect(screen.queryByText("Unidad")).not.toBeInTheDocument()
    expect(screen.queryByText("kg")).not.toBeInTheDocument()
    expect(store.list).toHaveBeenCalledWith("consumidor_final", undefined, [], [])
  })

  it("con sabores muestra \"desde\" el precio más bajo y lleva a elegir sabor (US-SAB-02/03)", async () => {
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [{ ...ROW, price: "15000", variant_count: 3 }],
      total: 1,
      categories: ["Tortas"],
    })
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.getByText(/desde/i)).toHaveTextContent(/15\.000/)
    expect(
      screen.queryByRole("button", { name: /agregar torta de chocolate/i }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: "Elegir sabor de Torta de chocolate" }),
    ).toHaveAttribute("href", "/tienda/p1")
  })

  it("con todos los sabores apagados muestra \"Sin stock\" y no ofrece elegir sabor (PS4)", async () => {
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [
        { ...ROW, price: "15000", variant_count: 2, sellable: false },
        { ...ROW, id: "p2", name: "Budín", price: "9000", variant_count: 2, sellable: true },
      ],
      total: 2,
      categories: ["Tortas"],
    })
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.getAllByText("Sin stock")).toHaveLength(1)
    expect(
      screen.queryByRole("link", { name: "Elegir sabor de Torta de chocolate" }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: /agregar torta de chocolate/i }),
    ).not.toBeInTheDocument()
    // The name still opens the detail, where each flavor shows "Sin stock".
    expect(screen.getByRole("link", { name: "Torta de chocolate" })).toHaveAttribute("href", "/tienda/p1")
    expect(screen.getByRole("link", { name: "Elegir sabor de Budín" })).toBeInTheDocument()
  })

  it("sin sabores no muestra \"desde\" y deja agregar como hoy", async () => {
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [{ ...ROW, variant_count: 0 }],
      total: 1,
      categories: ["Tortas"],
    })
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.queryByText(/desde/i)).not.toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: /agregar torta de chocolate/i }),
    ).toBeEnabled()
  })

  it("dispara view_item_list con los items GA4 tras cargar la lista", async () => {
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")

    expect(analytics.trackEvent).toHaveBeenCalledWith("view_item_list", {
      items: [
        {
          item_id: "p1",
          item_name: "Torta de chocolate",
          price: 17500,
          quantity: 1,
          currency: "ARS",
        },
      ],
    })
  })

  it("el nombre del producto enlaza al detalle de la tienda (portal)", async () => {
    renderWithProviders(<ProductsCatalog />)

    const link = await screen.findByRole("link", { name: "Torta de chocolate" })
    expect(link).toHaveAttribute("href", "/tienda/p1")
  })

  it("muestra el precio de la audiencia elegida y pide esa lista (admin)", async () => {
    auth.role = "admin"
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(store.list).toHaveBeenCalledWith("revendedores", undefined, [], [])

    await user.click(screen.getByText("Consumidor final"))
    await screen.findAllByText("Torta de chocolate")
    expect(store.list).toHaveBeenCalledWith("consumidor_final", undefined, [], [])
  })

  it("exporta CSV/PDF de la audiencia seleccionada (admin)", async () => {
    auth.role = "admin"
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    await user.click(screen.getByRole("button", { name: "Exportar CSV" }))
    expect(pricing.csv).toHaveBeenCalledWith("revendedores")
    await user.click(screen.getByRole("button", { name: "Exportar PDF" }))
    expect(pricing.pdf).toHaveBeenCalledWith("revendedores")
  })

  it("sin sesión no carga precios y muestra la invitación a iniciar sesión", async () => {
    auth.role = ""
    renderWithProviders(<ProductsCatalog />)

    const link = await screen.findByRole("link", { name: /iniciar sesión/i })
    expect(link).toHaveAttribute("href", "/login")
    expect(screen.queryByRole("status", { name: "Cargando" })).not.toBeInTheDocument()
    expect(store.list).not.toHaveBeenCalled()
  })

  it("si falla la carga muestra un error con reintento y reintenta", async () => {
    auth.role = "customer"
    store.list.mockRejectedValueOnce(new Error("Sin conexión"))
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    expect(
      await screen.findByText("No se pudieron cargar los productos"),
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Reintentar" }))
    expect(store.list).toHaveBeenCalledTimes(2)

    await screen.findByText("Torta de chocolate")
  })

  it("el botón Agregar declara min-height 44px para el pulgar (portal)", async () => {
    auth.role = "customer"
    renderWithProviders(<ProductsCatalog />)

    const button = await screen.findByRole("button", { name: /agregar torta de chocolate/i })
    const cssName = (button.getAttribute("class") ?? "").split(/\s+/).pop() ?? ""
    let hasMinHeight44 = false
    for (const sheet of Array.from(document.styleSheets)) {
      let rules: CSSRuleList | null = null
      try {
        rules = sheet.cssRules
      } catch {
        continue
      }
      // Las reglas pueden estar anidadas en @layer, se busca en el texto
      // completo de cada regla.
      for (const rule of Array.from(rules ?? [])) {
        if (
          rule.cssText?.includes(cssName) &&
          /min-height:\s*44px/.test(rule.cssText ?? "")
        ) {
          hasMinHeight44 = true
        }
      }
    }
    expect(hasMinHeight44).toBe(true)
  })

  it("filtra por tag y lo manda al backend (RF-P3-07)", async () => {
    auth.role = "customer"
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [{ ...ROW, tags: ["vegano"] }],
      total: 1,
      categories: ["Tortas"],
    })
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    const chip = await screen.findByRole("button", { name: "vegano" })
    await user.click(chip)

    expect(store.list).toHaveBeenLastCalledWith("consumidor_final", undefined, ["vegano"], [])
  })
  it("muestra la miniatura por el optimizador de Next con sizes 40px (US-IMG-03)", async () => {
    const url = "https://img.example.com/media/products/p1/0123456789abcdef.webp"
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [{ ...ROW, image_url: url, image_placeholder: BLUR }],
      total: 1,
      categories: ["Tortas"],
    })
    renderWithProviders(<ProductsCatalog />)

    const img = await screen.findByRole("img", { name: "Imagen de Torta de chocolate" })
    expect(img).toHaveAttribute("sizes", "40px")
    expect(img).toHaveAttribute("loading", "lazy")
    expect(img.getAttribute("src")).toBe(url)
    expect(img.getAttribute("style")).toContain(BLUR.split(",")[1])
  })

  it("sin foto deja la caja vacía y no pide imagen (US-IMG-03)", async () => {
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.queryByRole("img", { name: /Imagen de/ })).not.toBeInTheDocument()
  })
});

describe("ProductsCatalog (alérgenos US-RES-01)", () => {
  beforeEach(() => {
    auth.role = "customer"
    nav.search = ""
    nav.replace.mockReset()
    store.list.mockReset()
    store.list.mockResolvedValue({
      audience: "consumidor_final",
      products: [{ ...ROW, allergens: ["tree_nuts", "egg"], allergens_reviewed: true }],
      total: 1,
      categories: [],
    })
  })

  it("applies ?ocultar= on open and ignores unknown values", async () => {
    nav.search = "ocultar=huevo,xyz"
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(store.list).toHaveBeenCalledWith("consumidor_final", undefined, [], ["egg"])
    expect(screen.getByRole("checkbox", { name: "Huevo" })).toBeChecked()
  })

  it("writes the filter to the URL with replace", async () => {
    nav.search = "q=torta"
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    await user.click(await screen.findByRole("checkbox", { name: "Leche" }))

    expect(nav.replace).toHaveBeenCalledWith("/?q=torta&ocultar=leche")
  })

  it("announces the count and shows the contains line and the notice", async () => {
    renderWithProviders(<ProductsCatalog />)

    expect(await screen.findByText("1 producto")).toHaveAttribute("aria-live", "polite")
    expect(screen.getByText("Contiene: frutos secos, huevo")).toBeInTheDocument()
    expect(await screen.findByText("Puede contener trazas de todo.")).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Ocultar los que contienen" })).toBeInTheDocument()
  })

  it("explains the empty list when frutos secos is hidden", async () => {
    nav.search = "ocultar=frutos-secos"
    store.list.mockResolvedValue({ audience: "consumidor_final", products: [], total: 0, categories: [] })
    const user = userEvent.setup()
    renderWithProviders(<ProductsCatalog />)

    expect(
      await screen.findByText(
        "Todos nuestros productos llevan harina de almendras, así que contienen frutos secos.",
      ),
    ).toBeInTheDocument()
    await user.click(screen.getAllByRole("button", { name: "Limpiar filtros" })[0])
    expect(nav.replace).toHaveBeenCalledWith("/")
  })

  it("shows the general empty state for other filters", async () => {
    nav.search = "ocultar=soja"
    store.list.mockResolvedValue({ audience: "consumidor_final", products: [], total: 0, categories: [] })
    renderWithProviders(<ProductsCatalog />)

    expect(await screen.findByText("No hay productos con esos filtros")).toBeInTheDocument()
    expect(screen.getByText("0 productos")).toBeInTheDocument()
  })

  it("offers no Sin TACC or Sin gluten chip", async () => {
    renderWithProviders(<ProductsCatalog />)

    await screen.findByText("Torta de chocolate")
    expect(screen.queryByText(/sin tacc|sin gluten/i)).not.toBeInTheDocument()
  })

  it("has no axe violations in the filter", async () => {
    const { container } = renderWithProviders(<ProductsCatalog />)
    await screen.findByText("Torta de chocolate")

    const results = await axe(container)
    expect(results.violations).toHaveLength(0)
  })
})

