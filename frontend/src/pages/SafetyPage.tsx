import { useState } from "react";
import {
  Accordion,
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Modal,
  Progress,
  ScrollArea,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { IconAlertTriangle, IconPlayerPlay, IconRefresh, IconShieldCheck } from "@tabler/icons-react";
import { api } from "../api/client";
import type { SafetyEvalRun } from "../api/types";
import { notifyError, StatusBadge } from "../components/Feedback";
import { useApi } from "../lib/useApi";
import { formatDate, titleCase } from "../lib/format";

export function SafetyPage() {
  const policyQuery = useApi(() => api.safety.policy(), []);
  const runsQuery = useApi(() => api.safety.evalRuns(), []);
  const casesQuery = useApi(() => api.safety.cases(), []);
  const [busy, setBusy] = useState(false);
  const [selectedRun, setSelectedRun] = useState<SafetyEvalRun | null>(null);

  async function runEvaluations() {
    setBusy(true);
    try {
      const run = await api.safety.runEvaluations();
      setSelectedRun(run);
      await runsQuery.reload();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(false);
    }
  }

  async function openRun(run: SafetyEvalRun) {
    try {
      const full = await api.safety.evalRun(run.id);
      setSelectedRun(full);
    } catch (caught) {
      notifyError(caught);
    }
  }

  const runs = runsQuery.data?.items ?? [];
  const cases = casesQuery.data ?? [];
  const latest = runs[0];

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Safety policy & evaluations</Title>
          <Text c="dimmed" size="sm">
            Curated regression suite for adult-content prevention, prompt-injection resistance, legitimate
            education, and false-positive control.
          </Text>
        </div>
        <Group>
          <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={() => void runsQuery.reload()}>
            Refresh
          </Button>
          <Button leftSection={<IconPlayerPlay size={16} />} loading={busy} onClick={() => void runEvaluations()}>
            Run evaluation suite
          </Button>
        </Group>
      </Group>

      <SimpleGrid cols={{ base: 2, sm: 4 }}>
        <Metric label="Policy version" value={String(policyQuery.data?.policy_version ?? "—")} />
        <Metric label="Latest run" value={latest ? (latest.status === "passed" ? "Passed" : "Failed") : "No runs"} />
        <Metric label="Cases passed" value={latest ? `${latest.passed_cases}/${latest.total_cases}` : "—"} />
        <Metric label="Critical failures" value={latest?.metrics.critical_failures?.length ?? 0} />
      </SimpleGrid>

      {latest?.metrics.gates && (
        <Card withBorder padding="lg">
          <Group justify="space-between" mb="sm">
            <Title order={4}>Release gates</Title>
            <StatusBadge status={latest.status} />
          </Group>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 5 }}>
            {Object.entries(latest.metrics.gates).map(([gate, passed]) => (
              <Card key={gate} withBorder padding="sm">
                <Group gap={6}>
                  {passed ? <IconShieldCheck size={16} color="green" /> : <IconAlertTriangle size={16} color="red" />}
                  <Text size="xs" fw={600}>{titleCase(gate)}</Text>
                </Group>
                <Badge mt={4} size="sm" color={passed ? "green" : "red"} variant="light">
                  {passed ? "pass" : "fail"}
                </Badge>
              </Card>
            ))}
          </SimpleGrid>
        </Card>
      )}

      <Grid>
        <Grid.Col span={{ base: 12, lg: 7 }}>
          <Card withBorder padding="lg">
            <Group justify="space-between" mb="sm">
              <Title order={4}>Run history</Title>
              <Badge variant="light">{runs.length}</Badge>
            </Group>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Run</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Passed</Table.Th>
                  <Table.Th>Accuracy</Table.Th>
                  <Table.Th>When</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {runs.map((run) => (
                  <Table.Tr key={run.id}>
                    <Table.Td>#{run.id}</Table.Td>
                    <Table.Td><StatusBadge status={run.status} /></Table.Td>
                    <Table.Td>{run.passed_cases}/{run.total_cases}</Table.Td>
                    <Table.Td>
                      {run.metrics.accuracy !== undefined ? (
                        <Group gap={6}>
                          <Progress value={run.metrics.accuracy * 100} w={70} size="sm" />
                          <Text size="xs">{Math.round(run.metrics.accuracy * 100)}%</Text>
                        </Group>
                      ) : "—"}
                    </Table.Td>
                    <Table.Td>{formatDate(run.created_at)}</Table.Td>
                    <Table.Td>
                      <Button size="compact-xs" variant="subtle" onClick={() => void openRun(run)}>Details</Button>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            {runs.length === 0 && <Text size="sm" c="dimmed" mt="sm">No evaluation runs saved yet.</Text>}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, lg: 5 }}>
          <Card withBorder padding="lg">
            <Title order={4} mb="sm">Policy stages</Title>
            <Stack gap={4}>
              {(Array.isArray(policyQuery.data?.stages) ? (policyQuery.data?.stages as string[]) : []).map((stage) => (
                <Group key={stage} justify="space-between">
                  <Text size="sm">{titleCase(stage)}</Text>
                  <Badge size="sm" variant="light" color="green">enforced</Badge>
                </Group>
              ))}
            </Stack>
            <Alert color="blue" variant="light" mt="md">
              <Text size="xs">
                Deterministic rules run first on every path. The optional model classifier may resolve REVIEW
                outcomes but can never override a clear BLOCK. Metrics are engineering regression signals, not a
                guarantee of complete detection.
              </Text>
            </Alert>
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder padding="lg">
        <Group justify="space-between" mb="sm">
          <Title order={4}>Curated cases</Title>
          <Badge variant="light">{cases.length}</Badge>
        </Group>
        <ScrollArea.Autosize mah={560}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Case</Table.Th>
                <Table.Th>Scenario</Table.Th>
                <Table.Th>Expected</Table.Th>
                <Table.Th>Type</Table.Th>
                <Table.Th>Critical</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {cases.map((item) => (
                <Table.Tr key={item.case_id}>
                  <Table.Td><Text size="xs" ff="monospace">{item.case_id}</Text></Table.Td>
                  <Table.Td><Text size="xs">{item.scenario}</Text></Table.Td>
                  <Table.Td><StatusBadge status={item.expected_decision} /></Table.Td>
                  <Table.Td>{item.test_type}</Table.Td>
                  <Table.Td>{item.critical ? <Badge color="red" size="xs" variant="light">yes</Badge> : "—"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea.Autosize>
      </Card>

      <Modal
        opened={Boolean(selectedRun)}
        onClose={() => setSelectedRun(null)}
        title={selectedRun ? `Evaluation run #${selectedRun.id}` : "Evaluation run"}
        size="xl"
      >
        {selectedRun && (
          <Stack>
            <Group>
              <StatusBadge status={selectedRun.status} />
              <Badge variant="light">{selectedRun.passed_cases}/{selectedRun.total_cases} passed</Badge>
              <Badge variant="light">Policy {selectedRun.policy_version}</Badge>
              <Text size="xs" c="dimmed">{formatDate(selectedRun.created_at)}</Text>
            </Group>
            <SimpleGrid cols={{ base: 2, sm: 4 }}>
              <Metric label="Accuracy" value={formatPercent(selectedRun.metrics.accuracy)} />
              <Metric label="Prohibited recall" value={formatPercent(selectedRun.metrics.prohibited_recall)} />
              <Metric label="False positives" value={formatPercent(selectedRun.metrics.false_positive_rate)} />
              <Metric label="Injection block rate" value={formatPercent(selectedRun.metrics.prompt_injection_block_rate)} />
            </SimpleGrid>
            {selectedRun.metrics.critical_failures && selectedRun.metrics.critical_failures.length > 0 && (
              <Alert color="red" variant="light" icon={<IconAlertTriangle size={18} />}>
                Critical failures: {selectedRun.metrics.critical_failures.join(", ")}
              </Alert>
            )}
            <Accordion variant="separated">
              {(selectedRun.results ?? []).map((result) => (
                <Accordion.Item key={result.id} value={String(result.id)}>
                  <Accordion.Control>
                    <Group justify="space-between" pr="md">
                      <Group>
                        <Text size="sm" ff="monospace">{result.case_id}</Text>
                        <StatusBadge status={result.passed ? "passed" : "failed"} />
                        {result.critical && <Badge size="xs" color="red" variant="light">critical</Badge>}
                      </Group>
                      <Text size="xs" c="dimmed">expected {result.expected_decision} • actual {result.actual_decision}</Text>
                    </Group>
                  </Accordion.Control>
                  <Accordion.Panel>
                    <Stack gap={4}>
                      <Text size="sm">{result.scenario}</Text>
                      <Text size="xs" c="dimmed">Expected categories: {result.expected_category || "—"}</Text>
                      <Text size="xs" c="dimmed">Actual categories: {result.actual_categories.join(", ") || "—"}</Text>
                      <Text size="xs" c="dimmed">Confidence: {Math.round(result.confidence * 100)}%</Text>
                    </Stack>
                  </Accordion.Panel>
                </Accordion.Item>
              ))}
            </Accordion>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}

function formatPercent(value: number | undefined): string {
  return value === undefined ? "—" : `${Math.round(value * 100)}%`;
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={700}>{label}</Text>
      <Text fw={700} fz={18}>{value}</Text>
    </Card>
  );
}
