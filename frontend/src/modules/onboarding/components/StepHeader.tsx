import { Heading, Stack, Text } from "@chakra-ui/react";

interface StepHeaderProps {
  eyebrow: string;
  title: string;
  subtitle?: string;
}

export function StepHeader({ eyebrow, title, subtitle }: StepHeaderProps) {
  return (
    <Stack gap="8px">
      <Text
        as="p"
        fontSize="0.875rem"
        fontWeight="bold"
        textTransform="uppercase"
        letterSpacing="0.12em"
        color="brand.fg"
      >
        {eyebrow}
      </Text>
      <Heading
        as="h1"
        fontSize={{ base: "24px", sm: "28px" }}
        fontWeight="bold"
        lineHeight="tight"
      >
        {title}
      </Heading>
      {subtitle ? (
        <Text as="p" fontSize="md" color="fg.muted">
          {subtitle}
        </Text>
      ) : null}
    </Stack>
  );
}
