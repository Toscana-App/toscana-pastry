import { Link } from "@chakra-ui/react";
import { usePathname } from "@/router/navigation";
import { PORTAL_CONTACT } from "./PortalFooter";

/** Checkout paths where the button must not cover the step's "Continuar". */
const RAISED_ON = "/checkout";

export function WhatsAppFloat() {
  const raised = usePathname() === RAISED_ON;
  return (
    <Link
      href={PORTAL_CONTACT.whatsappUrl}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Contactar por WhatsApp"
      position="fixed"
      bottom={raised ? { base: 24, md: 6 } : 6}
      right={6}
      zIndex={40}
      touchAction="manipulation"
      boxSize={14}
      borderRadius="full"
      bg="#25D366"
      color="white"
      display="flex"
      alignItems="center"
      justifyContent="center"
      boxShadow="lg"
      _hover={{ transform: "scale(1.06)" }}
      _active={{ transform: "scale(0.97)" }}
      transition="transform 150ms ease-out"
      _motionReduce={{ transition: "none", _hover: { transform: "none" } }}
    >
      <svg className="icon-inline" width={28} height={28} aria-hidden="true">
        <use xlinkHref="#whatsapp" />
      </svg>
    </Link>
  );
}
