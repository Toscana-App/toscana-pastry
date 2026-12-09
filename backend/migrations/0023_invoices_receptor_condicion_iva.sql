-- 0023_invoices_receptor_condicion_iva
-- RG 5616/2024 (ARCA): desde 01/12/2026 el CAE exige CondicionIVAReceptorId.
-- Los comprobantes existentes son Factura C a Consumidor Final, por lo que
-- el default 5 es semánticamente correcto (sin reescritura de datos).

-- Upgrade
ALTER TABLE invoices ADD COLUMN receptor_condicion_iva INTEGER NOT NULL DEFAULT 5;