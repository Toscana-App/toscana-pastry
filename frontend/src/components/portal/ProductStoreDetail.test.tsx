import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { ProductStoreDetail } from "./ProductStoreDetail";

const store = vi.hoisted(() => ({
  detail: vi.fn(),
}));
const cart = vi.hoisted(() => ({ add: vi.fn(), addMany: vi.fn() }));
const toast = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
}));
const analytics = vi.hoisted(() => ({ trackEvent: vi.fn() }));

vi.mock("@/services/storeService", () => ({
  fetchStoreDetail: store.detail,
}));
vi.mock("@/services/cartService", () => ({
  addCartItem: cart.add,
  addCartItems: cart.addMany,
  cartLineErrorOf: () => null,
}));
vi.mock("goey-toast", () => ({ gooeyToast: toast }));
vi.mock("@/modules/storefront/service", () => ({
  fetchAllergenNotice: vi.fn(async () => "Puede contener trazas."),
}));
vi.mock("@/lib/analytics", () => ({
  trackEvent: analytics.trackEvent,
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { role: "customer" } }),
}));
vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

const BLUR = "data:image/webp;base64,UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD";

const DETAIL = {
  id: "p1",
  name: "Torta de chocolate",
  category: "Tortas",
  description: "Bizcochuel húmedo, cobertura de chocolate.",
  image_url: "/media/products/p1.jpg",
  image_placeholder: null,
  price: "17500",
  servings: 12,
  prep_time_min: 90,
  tags: ["sin gluten", "vegano"],
};

describe("ProductStoreDetail (portal)", () => {
  beforeEach(() => {
    store.detail.mockReset();
    cart.add.mockReset();
    cart.addMany.mockReset();
    toast.success.mockClear();
    toast.error.mockClear();
    analytics.trackEvent.mockClear();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('shows the "Qué contiene" section and never a Sin gluten tag', async () => {
    store.detail.mockResolvedValueOnce({
      ...DETAIL,
      allergens: ["tree_nuts"],
      allergens_reviewed: false,
    });

    renderWithProviders(<ProductStoreDetail id="p1" />);

    expect(await screen.findByRole("region", { name: "Qué contiene" })).toBeInTheDocument();
    expect(screen.getByText("Frutos secos")).toBeInTheDocument();
    expect(screen.getByText("Ingredientes sin confirmar. Consultanos por WhatsApp.")).toBeInTheDocument();
    expect(await screen.findByText("Puede contener trazas.")).toBeInTheDocument();
    expect(screen.queryByText("sin gluten")).not.toBeInTheDocument();
    expect(screen.getByText("vegano")).toBeInTheDocument();
  });

  it("muestra imagen, categoría, descripción, porciones, tiempo y precio", async () => {
    store.detail.mockResolvedValueOnce(DETAIL);

    renderWithProviders(<ProductStoreDetail id="p1" />);

    expect(await screen.findByText("Torta de chocolate")).toBeInTheDocument();
    expect(screen.getByText("Tortas")).toBeInTheDocument();
    expect(
      screen.getByText("Bizcochuel húmedo, cobertura de chocolate."),
    ).toBeInTheDocument();
    expect(screen.getByText(/12 porciones/)).toBeInTheDocument();
    expect(screen.getByText(/90 min/)).toBeInTheDocument();
    expect(screen.getByText(/17.500/)).toBeInTheDocument();
    expect(
      screen.getByAltText("Imagen de Torta de chocolate"),
    ).toBeInTheDocument();
  });

  const WITH_VARIANTS = {
    ...DETAIL,
    price: "15000",
    variants: [
      { id: "v1", name: "Chocolate", price: "15000", available: true },
      { id: "v2", name: "Frutilla", price: "16500", available: false },
      { id: "v3", name: "Dulce de leche", price: "17000", available: true },
    ],
  };

  it("con sabores lista cada uno con su precio y marca \"Sin stock\" (US-SAB-02)", async () => {
    store.detail.mockResolvedValueOnce(WITH_VARIANTS);
    renderWithProviders(<ProductStoreDetail id="p1" />);

    const list = await screen.findByRole("list", { name: "Sabores" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("Chocolate");
    expect(items[0]).toHaveTextContent(/15\.000/);
    expect(items[0]).not.toHaveTextContent("Sin stock");
    expect(items[1]).toHaveTextContent("Frutilla");
    expect(items[1]).toHaveTextContent(/16\.500/);
    expect(items[1]).toHaveTextContent("Sin stock");
    expect(items[1]).toHaveAttribute("aria-disabled", "true");
    expect(items[2]).toHaveTextContent(/17\.000/);
    expect(screen.getByText(/precio desde/i)).toBeInTheDocument();
    // Adding goes through the flavor picker, never a line without a flavor.
    expect(
      screen.queryByRole("button", { name: /agregar torta de chocolate al carrito/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Agregar al carrito" })).toBeDisabled();
    expect(screen.queryByText("Por ahora no hay sabores para comprar.")).not.toBeInTheDocument();
  });

  it("con todos los sabores apagados se ve el producto con \"Sin stock\" en cada uno y no se puede agregar (PS4)", async () => {
    store.detail.mockResolvedValueOnce({
      ...DETAIL,
      price: "15000",
      variants: [
        { id: "v1", name: "Chocolate", price: "15000", available: false },
        { id: "v2", name: "Frutilla", price: "16500", available: false },
      ],
    });
    renderWithProviders(<ProductStoreDetail id="p1" />);

    const list = await screen.findByRole("list", { name: "Sabores" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    for (const item of items) {
      expect(item).toHaveTextContent("Sin stock");
      expect(item).toHaveAttribute("aria-disabled", "true");
    }
    expect(screen.getByRole("button", { name: "Sumar uno de Chocolate" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Sumar uno de Frutilla" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Agregar al carrito" })).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: /agregar torta de chocolate al carrito/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Por ahora no hay sabores para comprar.")).toBeInTheDocument();
  });

  it("con sabores agrega las cantidades elegidas en un batch y manda GA4 por sabor (US-SAB-03)", async () => {
    store.detail.mockResolvedValueOnce(WITH_VARIANTS);
    cart.addMany.mockResolvedValueOnce({});
    const user = userEvent.setup();
    renderWithProviders(<ProductStoreDetail id="p1" />);

    const moreChocolate = await screen.findByRole("button", { name: "Sumar uno de Chocolate" });
    await user.click(moreChocolate);
    await user.click(moreChocolate);
    await user.click(screen.getByRole("button", { name: "Sumar uno de Dulce de leche" }));
    await user.click(screen.getByRole("button", { name: "Agregar 3 al carrito" }));

    expect(cart.addMany).toHaveBeenCalledWith("p1", [
      { variant_id: "v1", qty: 2 },
      { variant_id: "v3", qty: 1 },
    ]);
    expect(cart.add).not.toHaveBeenCalled();
    expect(analytics.trackEvent).toHaveBeenCalledWith("add_to_cart", {
      items: [
        expect.objectContaining({ item_id: "p1", item_variant: "Chocolate", price: 15000, quantity: 2 }),
        expect.objectContaining({ item_id: "p1", item_variant: "Dulce de leche", price: 17000, quantity: 1 }),
      ],
    });
    expect(toast.success).toHaveBeenCalled();
  });

  it("si el batch falla no manda add_to_cart y muestra el error", async () => {
    store.detail.mockResolvedValueOnce(WITH_VARIANTS);
    cart.addMany.mockRejectedValueOnce(new Error("boom"));
    const user = userEvent.setup();
    renderWithProviders(<ProductStoreDetail id="p1" />);

    await user.click(await screen.findByRole("button", { name: "Sumar uno de Chocolate" }));
    await user.click(screen.getByRole("button", { name: "Agregar 1 al carrito" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/no se pudo agregar/i);
    expect(analytics.trackEvent).not.toHaveBeenCalledWith("add_to_cart", expect.anything());
  });

  it("sin sabores no muestra la lista y deja agregar como hoy", async () => {
    store.detail.mockResolvedValueOnce({ ...DETAIL, variants: [] });
    renderWithProviders(<ProductStoreDetail id="p1" />);

    const button = await screen.findByRole("button", {
      name: /agregar torta de chocolate al carrito/i,
    });
    expect(button).toBeEnabled();
    expect(screen.queryByRole("list", { name: "Sabores" })).not.toBeInTheDocument();
    expect(screen.queryByText(/desde/i)).not.toBeInTheDocument();
  });

  it("muestra la foto por el optimizador de Next, cuadrada y con sizes responsivo (US-IMG-03)", async () => {
    const url = "https://img.example.com/media/products/p1/0123456789abcdef.webp";
    store.detail.mockResolvedValueOnce({
      ...DETAIL,
      image_url: url,
      image_placeholder: BLUR,
    });

    renderWithProviders(<ProductStoreDetail id="p1" />);

    const img = await screen.findByRole("img", {
      name: "Imagen de Torta de chocolate",
    });
    expect(img).toHaveAttribute("sizes", "(min-width: 48em) 352px, 100vw");
    // First thing on the page, likely its LCP: load it right away.
    expect(img).toHaveAttribute("loading", "eager");
    expect(img).toHaveAttribute("fetchpriority", "high");
    expect(img).toHaveAttribute("width", "352");
    expect(img).toHaveAttribute("height", "352");
    expect(img.getAttribute("src")).toBe(url);
    expect(img.getAttribute("style")).toContain(BLUR.split(",")[1]);
  });

  it("sin foto muestra la caja vacía y ninguna imagen (US-IMG-03)", async () => {
    store.detail.mockResolvedValueOnce({ ...DETAIL, image_url: null });

    renderWithProviders(<ProductStoreDetail id="p1" />);

    await screen.findByText("Torta de chocolate");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("agrega al carrito con el id del producto", async () => {
    store.detail.mockResolvedValueOnce(DETAIL);
    cart.add.mockResolvedValueOnce({});
    const user = userEvent.setup();

    renderWithProviders(<ProductStoreDetail id="p1" />);
    await screen.findByText("Torta de chocolate");

    await user.click(screen.getByRole("button", { name: /al carrito/i }));

    expect(cart.add).toHaveBeenCalledWith("p1", 1);
    expect(toast.success).toHaveBeenCalled();
  });

  it("dispara view_item con el shape GA4 tras cargar el detalle", async () => {
    store.detail.mockResolvedValueOnce(DETAIL);

    renderWithProviders(<ProductStoreDetail id="p1" />);
    await screen.findByText("Torta de chocolate");

    expect(analytics.trackEvent).toHaveBeenCalledWith("view_item", {
      item: {
        item_id: "p1",
        item_name: "Torta de chocolate",
        price: 17500,
        quantity: 1,
        currency: "ARS",
      },
    });
  });

  it("dispara select_item y add_to_cart tras agregar al carrito con éxito", async () => {
    store.detail.mockResolvedValueOnce(DETAIL);
    cart.add.mockResolvedValueOnce({});
    const user = userEvent.setup();

    renderWithProviders(<ProductStoreDetail id="p1" />);
    await screen.findByText("Torta de chocolate");
    await user.click(screen.getByRole("button", { name: /al carrito/i }));

    expect(analytics.trackEvent).toHaveBeenCalledWith("select_item", {
      item: expect.objectContaining({
        item_id: "p1",
        price: 17500,
        quantity: 1,
        currency: "ARS",
      }),
    });
    expect(analytics.trackEvent).toHaveBeenCalledWith("add_to_cart", {
      item: expect.objectContaining({
        item_id: "p1",
        price: 17500,
        quantity: 1,
        currency: "ARS",
      }),
    });
  });

  it("no dispara select_item ni add_to_cart si agregar al carrito falla", async () => {
    store.detail.mockResolvedValueOnce(DETAIL);
    cart.add.mockRejectedValueOnce(new Error("cart_error"));
    const user = userEvent.setup();

    renderWithProviders(<ProductStoreDetail id="p1" />);
    await screen.findByText("Torta de chocolate");
    await user.click(screen.getByRole("button", { name: /al carrito/i }));

    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    expect(analytics.trackEvent).not.toHaveBeenCalledWith(
      "select_item",
      expect.anything(),
    );
    expect(analytics.trackEvent).not.toHaveBeenCalledWith(
      "add_to_cart",
      expect.anything(),
    );
  });

  it("muestra un estado amable cuando el producto no está disponible (404)", async () => {
    store.detail.mockRejectedValueOnce(new Error("product_not_found"));

    renderWithProviders(<ProductStoreDetail id="p1" />);

    expect(
      await screen.findByText(/no está disponible/),
    ).toBeInTheDocument();
  });
});
