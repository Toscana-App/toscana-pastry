import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { Provider } from "@/providers/ChakraProvider";
import type { ProductDetail } from "../types";
import { ProductDetailPage } from "./ProductDetailPage";

const mocks = vi.hoisted(() => ({
  role: "admin",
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
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));

vi.mock("../hooks/useProductDetail", () => ({
  useProductDetail: () => ({
    product: mocks.product,
    loading: false,
    error: null,
    reload: vi.fn(),
  }),
}));

function buildProduct(overrides: Partial<ProductDetail> = {}): ProductDetail {
  return {
    id: "p1",
    name: "Alfajor de almendras",
    category: "Alfajores",
    description: "",
    prep_time_min: 30,
    servings: 12,
    difficulty: "simple",
    complete: false,
    missing_ingredients: [],
    available: true,
    image_url: null,
    image_placeholder: null,
    tags: [],
    price: null,
    price_per_serving: null,
    recipe: [],
    ...overrides,
  };
}

function renderPage() {
  return render(
    <Provider>
      <ProductDetailPage productId="p1" />
    </Provider>,
  );
}

beforeEach(() => {
  mocks.role = "admin";
  mocks.product = buildProduct();
});

afterEach(() => {
  cleanup();
});

describe("ProductDetailPage image upload hint", () => {
  it("tells the admin the 15 MB upload limit", () => {
    renderPage();

    expect(
      screen.getByText("JPEG, PNG o WebP · hasta 15 MB · mínimo 200×200 px."),
    ).toBeInTheDocument();
  });

  it("hides the upload hint from non-admin roles", () => {
    mocks.role = "negocio";
    renderPage();

    expect(screen.queryByText(/hasta 15 MB/)).not.toBeInTheDocument();
  });
});
