import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import type { PriceBreakdown, ProductDetail, VariantDetail } from "../types";
import { ProductDetailPage } from "./ProductDetailPage";

const mocks = vi.hoisted(() => ({
  product: null as ProductDetail | null,
}));

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "u1", role: "admin" } }),
}));

vi.mock("../hooks/useProductDetail", () => ({
  useProductDetail: () => ({
    product: mocks.product,
    loading: false,
    error: null,
    reload: vi.fn(),
  }),
}));

function price(rounded: number): PriceBreakdown {
  return {
    materials: 0,
    waste: 0,
    materials_con_merma: 0,
    labor: 0,
    gas: 0,
    base: 0,
    margin_pct: "0",
    final: rounded,
    rounded,
  };
}

function variant(overrides: Partial<VariantDetail>): VariantDetail {
  return {
    id: "v1",
    name: "Chocolate",
    available: true,
    position: 0,
    extras: [],
    complete: true,
    missing_ingredients: [],
    price: price(120000),
    price_per_serving: null,
    prices: null,
    ...overrides,
  };
}

const BASE: ProductDetail = {
  id: "p1",
  name: "Budín mediano",
  category: "Budines",
  description: "",
  prep_time_min: 60,
  servings: 1,
  difficulty: "simple",
  complete: true,
  missing_ingredients: [],
  available: true,
  image_url: null,
  image_placeholder: null,
  tags: [],
  price: price(100000),
  price_per_serving: null,
  recipe: [],
};

beforeEach(() => {
  mocks.product = { ...BASE };
});

describe("ProductDetailPage — sabores (US-SAB-01 T10)", () => {
  it("un producto con 2 sabores muestra 2 filas con su precio", async () => {
    const user = userEvent.setup();
    mocks.product = {
      ...BASE,
      variants: [
        variant({
          extras: [
            {
              ingredient_id: "cacao",
              ingredient_name: "Cacao",
              qty: "50",
              unit: "g",
              purchase_unit: "kg",
              price_per_unit: 4000,
              line_cost: 20000,
              missing: false,
            },
          ],
        }),
        variant({
          id: "v2",
          name: "Limón",
          available: false,
          position: 1,
          price: price(105000),
        }),
      ],
    };
    renderWithProviders(<ProductDetailPage productId="p1" />);

    await user.click(screen.getByRole("tab", { name: "Sabores" }));
    const table = screen.getByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);

    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("Chocolate")).toBeInTheDocument();
    expect(within(rows[0]).getByText(/Cacao 50 g/)).toBeInTheDocument();
    expect(within(rows[0]).getByText(/1\.200/)).toBeInTheDocument();
    expect(within(rows[1]).getByText("Limón")).toBeInTheDocument();
    expect(within(rows[1]).getByText("No disponible")).toBeInTheDocument();
    expect(within(rows[1]).getByText(/1\.050/)).toBeInTheDocument();
  });

  it("un sabor con precio incompleto se marca 'sin precio'", async () => {
    const user = userEvent.setup();
    mocks.product = {
      ...BASE,
      variants: [variant({ complete: false, price: null, missing_ingredients: ["Cacao"] })],
    };
    renderWithProviders(<ProductDetailPage productId="p1" />);

    await user.click(screen.getByRole("tab", { name: "Sabores" }));
    const row = within(screen.getByRole("table")).getAllByRole("row")[1];
    expect(within(row).getByText("sin precio")).toBeInTheDocument();
  });

  it("sin sabores se ve como hoy (sin pestaña Sabores)", () => {
    mocks.product = { ...BASE, variants: [] };
    renderWithProviders(<ProductDetailPage productId="p1" />);

    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Información",
      "Ingredientes",
      "Qué contiene",
      "Preparación",
      "Costos",
    ]);
  });
});

describe("ProductDetailPage — alérgenos (US-RES-01)", () => {
  it('shows the "Qué contiene" tab and the not-reviewed badge', async () => {
    mocks.product = { ...BASE, allergens: ["tree_nuts"], allergens_reviewed: false };
    const user = userEvent.setup();
    renderWithProviders(<ProductDetailPage productId="p1" />);

    expect(screen.getAllByText("Ingredientes sin revisar").length).toBeGreaterThan(0);
    await user.click(screen.getByRole("tab", { name: "Qué contiene" }));
    expect(await screen.findByRole("button", { name: "Guardar" })).toBeInTheDocument();
  });
});

