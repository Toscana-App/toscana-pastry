import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchPaymentMethods } from "../service";
import { usePaymentMethods } from "./usePaymentMethods";

vi.mock("../service", () => ({ fetchPaymentMethods: vi.fn() }));

const mocked = vi.mocked(fetchPaymentMethods);

describe("usePaymentMethods", () => {
  beforeEach(() => {
    mocked.mockReset();
  });

  it("starts loading and then holds the methods", async () => {
    mocked.mockResolvedValue({ methods: ["cash"], transfer_account: null });
    const { result } = renderHook(() => usePaymentMethods());

    expect(result.current.state).toEqual({ kind: "loading" });
    await waitFor(() =>
      expect(result.current.state).toEqual({
        kind: "ready",
        data: { methods: ["cash"], transfer_account: null },
      }),
    );
  });

  it("reports an error and loads again on retry", async () => {
    mocked.mockRejectedValueOnce(new Error("boom"));
    mocked.mockResolvedValueOnce({ methods: ["cash"], transfer_account: null });
    const { result } = renderHook(() => usePaymentMethods());

    await waitFor(() => expect(result.current.state).toEqual({ kind: "error" }));
    act(() => result.current.retry());

    expect(result.current.state).toEqual({ kind: "loading" });
    await waitFor(() => expect(result.current.state.kind).toBe("ready"));
    expect(mocked).toHaveBeenCalledTimes(2);
  });
});
