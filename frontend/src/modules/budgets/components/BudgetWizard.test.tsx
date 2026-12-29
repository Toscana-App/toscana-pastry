import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Provider } from "@/providers/ChakraProvider";
import { BudgetWizard } from "./BudgetWizard";

const mocks = vi.hoisted(() => ({
  create: vi.fn(),
  list: vi.fn(),
  push: vi.fn(),
  createWithAdoption: vi.fn(),
  updateAddress: vi.fn(),
  getDetail: vi.fn(),
}));

vi.mock("../service", () => ({ budgetsService: { create: mocks.create } }));
vi.mock("@/modules/orders/service", () => ({
  customersService: {
    create: mocks.create,
    createWithAdoption: mocks.createWithAdoption,
    updateAddress: mocks.updateAddress,
  },
}));
vi.mock("@/modules/products/service", () => ({
  productsService: { list: mocks.list, getDetail: mocks.getDetail },
}));
vi.mock("@/router/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));

const row = (key: number, product_id = "", price = "") => ({ key, product_id, qty: "1", price });

function seedDraft(
  mode: "manual" | "cost_plus",
  rows: ReturnType<typeof row>[],
  step = 2,
  deliveryAddress = "",
  customerAddress: string | null = null,
) {
  window.sessionStorage.setItem(
    "budget_wizard_draft",
    JSON.stringify({
      step,
      name: "Ana",
      phone: "1",
      deliveryAddress,
      customer: { id: "c1", name: "Ana", phone: "1", delivery_address: customerAddress },
      mode,
      margin: "",
      rows,
    }),
  );
}

function renderWizard() {
  return render(
    <Provider>
      <BudgetWizard />
    </Provider>,
  );
}

beforeEach(() => {
  window.sessionStorage.clear();
  mocks.list.mockResolvedValue({
    items: [
      { id: "p1", name: "Prod 1", price_final: 1000, tags: ["sin gluten", "sin lactosa", "vegetariano"] },
      { id: "p2", name: "Prod 2", price_final: 2000, tags: [] },
    ],
    total: 2,
    page: 1,
    page_size: 100,
  });
  mocks.create.mockResolvedValue({ id: "b1" });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("BudgetWizard", () => {
  it("gives new rows a monotonic key after removing a middle row", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1), row(2), row(3)]);
    renderWizard();
    await user.click(await screen.findByLabelText("Quitar línea 1"));
    await user.click(screen.getByRole("button", { name: "+ Agregar producto" }));
    const qty3 = screen.getByLabelText("Cantidad de la línea 3");
    await user.clear(qty3);
    await user.type(qty3, "7");
    expect(screen.getByLabelText("Cantidad de la línea 1")).toHaveValue(1);
    expect(screen.getByLabelText("Cantidad de la línea 2")).toHaveValue(1);
    expect(qty3).toHaveValue(7);
  });

  it("does not send price_override in cost_plus even if the draft kept prices", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1, "p1", "25")], 3);
    renderWizard();
    await user.click(await screen.findByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalled());
    expect(mocks.create.mock.calls[0][0].items[0].price_override).toBeNull();
  });

  it("sends price_override in cents in manual mode", async () => {
    const user = userEvent.setup();
    seedDraft("manual", [row(1, "p1", "25")], 3);
    renderWizard();
    await user.click(await screen.findByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalled());
    expect(mocks.create.mock.calls[0][0].items[0].price_override).toBe(2500);
  });
});

describe("BudgetWizard — dirección de entrega (RF-P7-03/06/07)", () => {
  it("paso 1: envía la dirección al crear el cliente", async () => {
    const user = userEvent.setup();
    mocks.createWithAdoption.mockResolvedValue({
      customer: { id: "c1", name: "Ana", phone: "112233", delivery_address: "Calle 1" },
      adopted: false,
    });
    renderWizard();

    await user.type(screen.getByLabelText("Nombre del cliente"), "Ana");
    await user.type(screen.getByLabelText("Teléfono del cliente"), "112233");
    await user.type(screen.getByLabelText("Dirección de entrega del cliente"), "Calle 1");
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    await waitFor(() => expect(mocks.createWithAdoption).toHaveBeenCalledTimes(1));
    expect(mocks.createWithAdoption).toHaveBeenCalledWith({
      name: "Ana",
      phone: "112233",
      delivery_address: "Calle 1",
    });
  });

  it("paso 1: cliente duplicado → sugerencia 'Usar datos existentes' con prellenado editable", async () => {
    const user = userEvent.setup();
    mocks.createWithAdoption.mockResolvedValue({
      customer: { id: "c9", name: "Ana", phone: "112233", delivery_address: "Av. Rivadavia 100" },
      adopted: true,
    });
    renderWizard();

    await user.type(screen.getByLabelText("Nombre del cliente"), "Ana");
    await user.type(screen.getByLabelText("Teléfono del cliente"), "112233");
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    const btn = await screen.findByRole("button", { name: "Usar datos existentes" });
    expect(screen.getByLabelText("Dirección de entrega del cliente")).toHaveValue("Av. Rivadavia 100");
    await user.click(btn);

    await screen.findByText("Modo de cálculo");
  });

  it("resumen: muestra la dirección y la envía al presupuesto", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1, "p1")], 3, "Av. San Martín 1234");
    renderWizard();

    expect(screen.getByText("Entrega: Av. San Martín 1234")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalledTimes(1));
    expect(mocks.create.mock.calls[0][0].delivery_address).toBe("Av. San Martín 1234");
  });

  it("resumen: persiste la dirección cambiada en el cliente reutilizado (PATCH)", async () => {
    const user = userEvent.setup();
    mocks.updateAddress.mockResolvedValue({ id: "c1", name: "Ana", phone: "1" });
    seedDraft("cost_plus", [row(1, "p1")], 3, "Calle Nueva 456", null);
    renderWizard();

    await user.click(await screen.findByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mocks.updateAddress).toHaveBeenCalledWith("c1", "Calle Nueva 456"));
  });

  it("resumen: sin dirección no manda el campo ni hace PATCH al cliente", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1, "p1")], 3);
    renderWizard();

    await user.click(await screen.findByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalledTimes(1));
    expect(mocks.create.mock.calls[0][0].delivery_address).toBeUndefined();
    expect(mocks.updateAddress).not.toHaveBeenCalled();
  });
});

describe("BudgetWizard — tags de restricción", () => {
  it("paso 2: al elegir un producto con tags muestra los chips (máx. 2 + +n)", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1)]);
    renderWizard();

    await user.selectOptions(await screen.findByLabelText("Producto de la línea 1"), "p1");

    expect(await screen.findByText("sin gluten")).toBeInTheDocument();
    expect(screen.getByText("sin lactosa")).toBeInTheDocument();
    expect(screen.queryByText("vegetariano")).not.toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
  });

  it("paso 2: un producto sin tags no muestra chips ni +n", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1)]);
    renderWizard();

    await user.selectOptions(await screen.findByLabelText("Producto de la línea 1"), "p2");

    expect(screen.queryByText(/sin gluten/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\+\d/)).not.toBeInTheDocument();
  });

  it("paso 3: la celda del producto muestra el nombre y los tags", async () => {
    seedDraft("cost_plus", [row(1, "p1")], 3);
    renderWizard();

    await screen.findByText("Prod 1");

    expect(screen.getByText("sin gluten")).toBeInTheDocument();
    expect(screen.getByText("sin lactosa")).toBeInTheDocument();
    expect(screen.queryByText("vegetariano")).not.toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
  });
});

describe("BudgetWizard — sabor por ítem (US-SAB-07)", () => {
  const flavor = (id: string, name: string, position: number) => ({
    id, name, available: true, position, extras: [], complete: true,
    missing_ingredients: [], price: null, price_per_serving: null, prices: null,
  });

  beforeEach(() => {
    mocks.list.mockResolvedValue({
      items: [
        { id: "p1", name: "Prod 1", price_final: 1000, tags: [], variant_count: 0 },
        { id: "p3", name: "Budín mediano", price_final: 3000, tags: [], variant_count: 2 },
      ],
      total: 2,
      page: 1,
      page_size: 100,
    });
    mocks.getDetail.mockResolvedValue({
      id: "p3",
      variants: [flavor("v-choco", "Chocolate", 1), flavor("v-vaini", "Vainilla", 2)],
    });
  });

  it("paso 2: un producto con sabores pide el sabor antes del resumen", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1)]);
    renderWizard();

    await user.selectOptions(await screen.findByLabelText("Producto de la línea 1"), "p3");
    const select = await screen.findByRole("combobox", { name: "Sabor de la línea 1" });
    await user.click(screen.getByRole("button", { name: "Ver resumen" }));
    expect(screen.getAllByText("Elegí un sabor").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Guardar presupuesto" })).not.toBeInTheDocument();

    await waitFor(() => expect(select).toBeEnabled());
    await user.selectOptions(select, "Chocolate");
    await user.click(screen.getByRole("button", { name: "Ver resumen" }));
    expect(await screen.findByText("Budín mediano · Chocolate")).toBeInTheDocument();
  });

  it("paso 2: un producto sin sabores no muestra el selector de sabor", async () => {
    const user = userEvent.setup();
    seedDraft("cost_plus", [row(1)]);
    renderWizard();

    await user.selectOptions(await screen.findByLabelText("Producto de la línea 1"), "p1");
    expect(screen.queryByRole("combobox", { name: "Sabor de la línea 1" })).not.toBeInTheDocument();
  });

  it("guarda dos ítems del mismo producto con sabores distintos", async () => {
    const user = userEvent.setup();
    seedDraft(
      "cost_plus",
      [
        { ...row(1, "p3"), variant_id: "v-choco", variant_name: "Chocolate" },
        { ...row(2, "p3"), variant_id: "v-vaini", variant_name: "Vainilla" },
        row(3, "p1"),
      ] as ReturnType<typeof row>[],
      3,
    );
    renderWizard();

    expect(await screen.findByText("Budín mediano · Chocolate")).toBeInTheDocument();
    expect(screen.getByText("Budín mediano · Vainilla")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Guardar presupuesto" }));
    await waitFor(() => expect(mocks.create).toHaveBeenCalled());
    expect(mocks.create.mock.calls[0][0].items).toEqual([
      { product_id: "p3", variant_id: "v-choco", qty: 1, price_override: null },
      { product_id: "p3", variant_id: "v-vaini", qty: 1, price_override: null },
      { product_id: "p1", qty: 1, price_override: null },
    ]);
  });
});
