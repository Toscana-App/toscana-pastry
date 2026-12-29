
import { Container, Heading } from "@chakra-ui/react";
import LeadForm from "@/components/contact/LeadForm";

function ContactoPage() {
  return (
    <Container maxW="2xl" py={10}>
      <Heading as="h1" fontSize="2xl" mb={6}>
        Contacto
      </Heading>
      <LeadForm />
    </Container>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/contact")({
  errorComponent: RouteErrorFallback,
  component: ContactoPage,
});
