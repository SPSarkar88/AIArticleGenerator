import { Button, Container, Stack, Text, Title } from "@mantine/core";
import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <Container py="xl">
      <Stack align="center">
        <Title order={1}>404</Title>
        <Text c="dimmed">That page does not exist in the editorial workspace.</Text>
        <Button component={Link} to="/">Back to projects</Button>
      </Stack>
    </Container>
  );
}
