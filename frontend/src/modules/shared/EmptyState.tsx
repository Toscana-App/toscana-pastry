import { Link as NextLink } from "@/router/navigation";
import type { AppHref } from "@/router/href";
import { Button, Flex, Heading, Text } from "@chakra-ui/react";

interface EmptyStateProps {
  title: string;
  description?: string;
  actionLabel?: string;
  actionHref?: AppHref;
}

export function EmptyState({
  title,
  description,
  actionLabel,
  actionHref,
}: EmptyStateProps) {
  return (
    <Flex direction="column" align="center" gap={3} py={16}>
      <Heading fontSize="lg" textWrap="balance">{title}</Heading>
      {description ? (
        <Text color="fg.muted" textAlign="center">
          {description}
        </Text>
      ) : null}
      {actionLabel && actionHref ? (
        <Button colorPalette="brand" asChild>
          <NextLink href={actionHref}>{actionLabel}</NextLink>
        </Button>
      ) : null}
    </Flex>
  );
}
