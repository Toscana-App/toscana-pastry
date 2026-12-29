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

const BLUR = "data:image/webp;base64,UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD";
const URL_ABS = "https://img.example.com/media/products/p1/0123456789abcdef.webp";

describe("ProductDetailPage product image (US-IMG-03)", () => {
  it("shows the photo through the Next optimizer at 160px", () => {
    mocks.product = buildProduct({ image_url: URL_ABS, image_placeholder: BLUR });
    renderPage();

    const img = screen.getByRole("img", { name: "Imagen de Alfajor de almendras" });
    expect(img).toHaveAttribute("sizes", "160px");
    expect(img).toHaveAttribute("loading", "lazy");
    expect(img).toHaveAttribute("width", "160");
    expect(img.getAttribute("src")).toBe(URL_ABS);
    expect(img.getAttribute("style")).toContain(BLUR.split(",")[1]);
  });

  it("says there is no image when the product has none", () => {
    renderPage();

    expect(screen.getByText("Sin imagen cargada.")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Imagen de/ })).not.toBeInTheDocument();
  });

  it("keeps the uploader and the remove button for the admin", () => {
    mocks.product = buildProduct({ image_url: URL_ABS });
    renderPage();

    expect(screen.getByLabelText("Subir imagen del producto")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quitar imagen" })).toBeInTheDocument();
  });
});
