import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { IconAlertTriangle, IconShieldCheck, IconShieldX } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Project, SafetyResult } from "../../api/types";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate, titleCase } from "../../lib/format";

const STAGES = [
  "project_input",
  "prompt",
  "pre_generation",
  "output",
  "edit",
  "regeneration",
  "review",
  "export",
];

export function SafetyTab({ project, onChanged }: { project: Project; onChanged: () => void }) {
  const statusQuery = useApi(() => api.safety.status(project.id), [project.id]);
  const eventsQuery = useApi(() => api.safety.events(project.id), [project.id]);
  const policyQuery = useApi(() => api.safety.policy(), []);
  const [text, setText] = useState("");
  const [stage, setStage] = useState<string>("prompt");
  const [checkResult, setCheckResult] = useState<SafetyResult | null>(null);
  const [busy, setBusy] = useState(false);

  async function runCheck() {
    if (!text.trim()) return;
    setBusy(true);
    try {
      const response = await api.safety.check(text, stage, project.id);
      setCheckResult(response.result);
      await Promise.all([statusQuery.reload(), eventsQuery.reload()]);
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(false);
    }
  }

  if (statusQuery.loading && !statusQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  const status = statusQuery.data;
  const events = eventsQuery.data ?? [];

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, lg: 5 }}>
        <Stack>
          <Card withBorder padding="lg">
            <Group mb="sm">
              <IconShieldCheck size={22} color="var(--mantine-color-indigo-6)" />
              <Title order={4}>Export readiness</Title>
            </Group>
            {status ? (
              <Stack>
                <Group>
                  {status.export_ready ? (
                    <Badge color="green" variant="light">Ready to export</Badge>
                  ) : (
                    <Badge color="orange" variant="light">Not ready</Badge>
                  )}
                  <Badge variant="light" color="gray">Project: {status.project_status}</Badge>
                  {status.latest_decision && <StatusBadge status={status.latest_decision} />}
                </Group>
                {status.reasons.length > 0 ? (
                  <Alert color="orange" icon={<IconAlertTriangle size={18} />} variant="light">
                    <Stack gap={4}>
                      {status.reasons.map((reason, index) => (
                        <Text key={index} size="sm">• {reason}</Text>
                      ))}
                    </Stack>
                  </Alert>
                ) : (
                  <Alert color="green" variant="light">All required checks passed.</Alert>
                )}
                <Text size="sm">Unresolved blocks: <b>{status.unresolved_blocks}</b></Text>
                {status.latest_event && (
                  <Text size="xs" c="dimmed">
                    Latest: {status.latest_event.stage} → {status.latest_event.decision} at {formatDate(status.latest_event.created_at)}
                  </Text>
                )}
              </Stack>
            ) : (
              <Text size="sm" c="dimmed">Safety status unavailable.</Text>
            )}
          </Card>

          <Card withBorder padding="lg">
            <Group mb="sm">
              <IconShieldX size={22} color="var(--mantine-color-indigo-6)" />
              <Title order={4}>Manual policy check</Title>
            </Group>
            <Stack>
              <Textarea
                label="Text to classify"
                minRows={4}
                value={text}
                onChange={(event) => setText(event.currentTarget.value)}
                placeholder="The server checks this text with the same deterministic policy used by all generation paths."
              />
              <Select
                label="Stage"
                data={STAGES}
                value={stage}
                onChange={(value) => setStage(value ?? "prompt")}
                allowDeselect={false}
              />
              <Button loading={busy} onClick={() => void runCheck()} disabled={!text.trim()}>
                Run safety check
              </Button>
              {checkResult && (
                <Alert
                  color={checkResult.decision === "allow" ? "green" : checkResult.decision === "review" ? "orange" : "red"}
                  variant="light"
                  title={`Decision: ${checkResult.decision}`}
                >
                  <Stack gap={4}>
                    <Text size="sm">{checkResult.reason}</Text>
                    {checkResult.categories.length > 0 && (
                      <Group gap={4}>
                        {checkResult.categories.map((category) => (
                          <Badge key={category} size="sm" variant="outline">{category}</Badge>
                        ))}
                      </Group>
                    )}
                    <Text size="xs" c="dimmed">
                      Confidence {Math.round(checkResult.confidence * 100)}% • {checkResult.classifier} • policy {checkResult.policy_version}
                    </Text>
                  </Stack>
                </Alert>
              )}
            </Stack>
          </Card>

          <Card withBorder padding="md">
            <Title order={5} mb="xs">Policy</Title>
            <SimpleGrid cols={2}>
              <Text size="sm">Version: {String(policyQuery.data?.policy_version ?? "—")}</Text>
              <Text size="sm">Decisions: {Array.isArray(policyQuery.data?.decisions) ? (policyQuery.data?.decisions as string[]).join(", ") : "—"}</Text>
            </SimpleGrid>
            <Text size="xs" c="dimmed" mt="sm">
              Deterministic rules run first. The optional classifier can only resolve REVIEW cases; it cannot override a clear BLOCK.
            </Text>
          </Card>
        </Stack>
      </Grid.Col>

      <Grid.Col span={{ base: 12, lg: 7 }}>
        <Card withBorder padding="lg">
          <Group justify="space-between" mb="sm">
            <Title order={4}>Safety events</Title>
            <Badge variant="light">{events.length}</Badge>
          </Group>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Stage</Table.Th>
                <Table.Th>Decision</Table.Th>
                <Table.Th>Categories</Table.Th>
                <Table.Th>Reason</Table.Th>
                <Table.Th>When</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {events.map((event) => (
                <Table.Tr key={event.id}>
                  <Table.Td>{titleCase(event.stage)}</Table.Td>
                  <Table.Td><StatusBadge status={event.decision} /></Table.Td>
                  <Table.Td>
                    {event.categories.length > 0
                      ? event.categories.map((category) => <Badge key={category} size="xs" variant="outline" mr={4}>{category}</Badge>)
                      : "—"}
                  </Table.Td>
                  <Table.Td><Text size="xs">{event.reason}</Text></Table.Td>
                  <Table.Td><Text size="xs">{formatDate(event.created_at)}</Text></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          {events.length === 0 && <Text size="sm" c="dimmed" mt="sm">No safety events recorded for this project.</Text>}
        </Card>
      </Grid.Col>
    </Grid>
  );
}
