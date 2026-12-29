
import { useEffect, useState } from "react";
import { useRouter } from "@/router/navigation";
import { Box, Button, Container, Heading, Flex } from "@chakra-ui/react";
import { ProfileSkeleton } from "@/components/ui/skeleton";

import { authService } from "@/services/authService";
import { useAuth } from "@/contexts/AuthContext";
import AddressBook from "@/components/profile/AddressBook";
import { ProfileCard } from "@/components/profile/ProfileCard";
import { User } from "@/types/auth";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { toaster } from "@/lib/toaster";

function ProfilePage() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const { logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    let cancelled = false;

    async function fetchProfile() {
      try {
        const response = await authService.getUser();
        if (cancelled) return;
        setUser({
          id: response.user_id,
          email: response.email,
          role: response.role,
          googleId: response.google_id,
        });
      } catch {
        if (cancelled) return;
        toaster.create({
          title: "¡Ups!",
          description: "No se pudo cargar la información de tu cuenta.",
          type: "error",
        });
        router.push("/login");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    fetchProfile();
    return () => {
      cancelled = true;
    };
  }, [router]);

  if (loading || !user) {
    return (
      <Container py={10}>
        <Box w="100%" maxW="672px" mx="auto">
          <ProfileSkeleton />
        </Box>
      </Container>
    );
  }

  return (
    <ProtectedRoute>
      <Container py={10}>
        <Flex
          direction="column"
          align="center"
          gap={6}
          width="100%"
          maxW="672px"
          mx="auto"
        >
          <Heading as="h1" fontSize="3xl" textWrap="balance">Mi cuenta</Heading>
          <ProfileCard user={user} />
          <Box w="100%">
            <AddressBook />
          </Box>
          <Button variant="outline" colorPalette="red" size="sm" onClick={logout}>
            Cerrar sesión
          </Button>
        </Flex>
      </Container>
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/profile")({
  errorComponent: RouteErrorFallback,
  component: ProfilePage,
});
