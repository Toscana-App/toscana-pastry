import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Provider } from "@/providers/ChakraProvider";
import type { ProductDetail } from "../types";
import { ProductDetailPage } from "./ProductDetailPage";

const mocks = vi.hoisted(() => ({
  role: "admin",
  product: null as ProductDetail | null,
  uploadImage: vi.fn(),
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

vi.mock("../service", () => ({
  productsService: {
    uploadImage: (...args: unknown[]) => mocks.uploadImage(...args),
    removeImage: vi.fn(),
    remove: vi.fn(),
    update: vi.fn(),
  },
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
  mocks.uploadImage.mockReset();
});

afterEach(() => {
  cleanup();
});

describe("ProductDetailPage image upload affordance (P1+P2)", () => {
  it("exposes the upload as an outline trigger, not a standalone visible input", () => {
    renderPage();

    const trigger = screen.getByRole("button", {
      name: "Subir imagen del producto",
    });
    expect(trigger).toBeInTheDocument();
    // The trigger is the control screen readers announce for the picker.
    expect(screen.getByLabelText("Subir imagen del producto")).toBe(trigger);
  });

  it("shows progress and the selected file name while the upload is in flight", async () => {
    let release!: () => void;
    mocks.uploadImage.mockReturnValue(
      new Promise<void>((resolve) => {
        release = resolve;
      }),
    );
    renderPage();

    const input = document.querySelector('input[type="file"]');
    expect(input).not.toBeNull();
    // Ark UI's hidden input listens to the "input" event (browsers fire
    // both input and change on file selection; jsdom needs the explicit one).
    fireEvent.input(input as HTMLInputElement, {
      target: {
        files: [new File(["jpg"], "foto-torta.jpg", { type: "image/jpeg" })],
      },
    });

    expect(await screen.findByText("Subiendo…")).toBeInTheDocument();
    const trigger = screen.getByRole("button", {
      name: "Subir imagen del producto",
    });
    expect(trigger).toBeDisabled();
    expect(screen.getByText("foto-torta.jpg")).toBeInTheDocument();

    release();
  });

  it("hides the upload trigger from non-admin roles", () => {
    mocks.role = "negocio";
    renderPage();

    expect(
      screen.queryByRole("button", { name: "Subir imagen del producto" }),
    ).not.toBeInTheDocument();
  });
});
