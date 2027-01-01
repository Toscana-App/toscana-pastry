"use client";

import { Skeleton, Stack, Switch, Text } from "@chakra-ui/react";
import { useEffect, useId, useState } from "react";
import { getMyProfile, updateMyProfile } from "@/lib/api";

type LoadState = "loading" | "ready" | "error";

/**
 * "Avisarme por email los cambios de mis pedidos": saved on every change.
 * On by default; a failed save puts the switch back and says so.
 */
export function OrderEmailsSwitch() {
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [checked, setChecked] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const hintId = useId();
  const errorId = useId();

  useEffect(() => {
    let cancelled = false;
    getMyProfile()
      .then((profile) => {
        if (cancelled) return;
        setChecked(profile.order_status_emails ?? true);
        setLoadState("ready");
      })
      .catch(() => {
        if (!cancelled) setLoadState("error");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const change = async (next: boolean) => {
    const previous = checked;
    setChecked(next);
    setSaving(true);
    setSaveFailed(false);
    try {
      const profile = await updateMyProfile({ order_status_emails: next });
      setChecked(profile.order_status_emails ?? next);
    } catch {
      setChecked(previous);
      setSaveFailed(true);
    } finally {
      setSaving(false);
    }
  };

  if (loadState === "loading") {
    return <Skeleton h="44px" w="full" aria-label="Cargando tus avisos por email" />;
  }

  if (loadState === "error") {
    return (
      <Text fontSize="sm" color="fg.muted">
        No pudimos cargar tus avisos por email.
      </Text>
    );
  }

  return (
    <Stack gap={1} w="full">
      <Switch.Root
        checked={checked}
        disabled={saving}
        minH="44px"
        justifyContent="space-between"
        w="full"
        onCheckedChange={(details) => void change(details.checked)}
      >
        <Switch.Label fontWeight="medium">
          Avisarme por email los cambios de mis pedidos
        </Switch.Label>
        <Switch.HiddenInput
          aria-describedby={saveFailed ? `${hintId} ${errorId}` : hintId}
        />
        <Switch.Control>
          <Switch.Thumb />
        </Switch.Control>
      </Switch.Root>
      <Text id={hintId} fontSize="sm" color="fg.muted">
        Te avisamos cuando lo confirmamos, cuando está listo y cuando lo entregamos.
      </Text>
      {saveFailed ? (
        <Text id={errorId} fontSize="sm" color="fg.error" role="alert">
          No pudimos guardar el cambio. Probá de nuevo.
        </Text>
      ) : null}
    </Stack>
  );
}
