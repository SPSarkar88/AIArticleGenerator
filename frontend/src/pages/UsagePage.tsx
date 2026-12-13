import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { IconInfoCircle, IconRefresh } from "@tabler/icons-react";
import { api } from "../api/client";
import type { UsageBucket, UsageTotals } from "../api/types";
import { StatusBadge } from "../components/Feedback";
import { useApi } from "../lib/useApi";
import { formatCost, formatDate, formatTokens, titleCase } from "../lib/format";

export function UsagePage() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const summary = useApi(
    () =>
      api.usage.summary({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      }),
    [dateFrom, dateTo],
  );
  const executions = useApi(() => api.executions.list({ limit: 100 }), []);
  const projects = useApi(() => api.projects.list({ limit: 200 }), []);

  const totals: UsageTotals | undefined = summary.data?.totals;
  const articles = (projects.data?.items ?? []).flatMap((project) => project.articles ?? []);
  const articleLabel = (key: string) => {
    if (key === "unassigned") return "Unassigned (project-level)";
    const match = articles.find((article) => String(article.id) === key);
    return match ? match.topic || match.title || `Article #${key}` : `Article #${key}`;
  };

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Usage & cost</Title>
          <Text c="dimmed" size="sm">
            Execution-level token counts grouped by article, task, provider, and model. Provider-reported values
            are kept separate from local estimates; unavailable usage is null, not zero.
          </Text>
        </div>
        <Group>
          <TextInput
            type="date"
            label="From"
            value={dateFrom}
            onChange={(event) => setDateFrom(event.currentTarget.value)}
          />
          <TextInput
            type="date"
            label="To"
            value={dateTo}
            onChange={(event) => setDateTo(event.currentTarget.value)}
          />
          <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={() => void summary.reload()}>
            Refresh
          </Button>
        </Group>
      </Group>

      {summary.loading && !summary.data ? (
        <Group justify="center" py="xl"><Loader /></Group>
      ) : (
        <>
          <SimpleGrid cols={{ base: 2, sm: 4, lg: 6 }}>
            <Metric label="Executions" value={totals?.executions ?? 0} />
            <Metric label="Failed" value={totals?.failed_executions ?? 0} />
            <Metric label="Input tokens" value={formatTokens(totals?.input_tokens)} />
            <Metric label="Output tokens" value={formatTokens(totals?.output_tokens)} />
            <Metric label="Estimated cost" value={formatCost(totals?.estimated_cost ?? null)} />
            <Metric label="Actual cost" value={formatCost(totals?.actual_cost ?? null)} />
          </SimpleGrid>

          <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />}>
            <Text size="sm">{summary.data?.note ?? "Usage is aggregated from execution records."}</Text>
            <Group mt="xs" gap="xs">
              <Badge variant="light">Reported: {totals?.reported_executions ?? 0}</Badge>
              <Badge variant="light" color="orange">Estimated: {totals?.estimated_executions ?? 0}</Badge>
              <Badge variant="light" color="gray">Unavailable: {totals?.unavailable_executions ?? 0}</Badge>
              <Badge variant="light" color="grape">Retries: {totals?.retried_executions ?? 0}</Badge>
            </Group>
          </Alert>

          <Grid>
            <Grid.Col span={{ base: 12, lg: 6 }}>
              <Card withBorder padding="md">
                <Title order={5} mb="sm">By task</Title>
                <BucketTable rows={summary.data?.by_task ?? []} />
              </Card>
            </Grid.Col>
            <Grid.Col span={{ base: 12, lg: 6 }}>
              <Card withBorder padding="md">
                <Title order={5} mb="sm">By provider</Title>
                <BucketTable rows={summary.data?.by_provider ?? []} />
              </Card>
            </Grid.Col>
            <Grid.Col span={{ base: 12, lg: 6 }}>
              <Card withBorder padding="md">
                <Title order={5} mb="sm">By model</Title>
                <BucketTable rows={summary.data?.by_model ?? []} />
              </Card>
            </Grid.Col>
            <Grid.Col span={{ base: 12, lg: 6 }}>
              <Card withBorder padding="md">
                <Title order={5} mb="sm">By project</Title>
                <BucketTable rows={summary.data?.by_project ?? []} />
              </Card>
            </Grid.Col>
            <Grid.Col span={{ base: 12, lg: 6 }}>
              <Card withBorder padding="md">
                <Title order={5} mb="sm">By article</Title>
                <BucketTable rows={summary.data?.by_article ?? []} label={articleLabel} />
              </Card>
            </Grid.Col>
          </Grid>
        </>
      )}

      <Card withBorder padding="md">
        <Group justify="space-between" mb="sm">
          <Title order={5}>Latest executions</Title>
          <Badge variant="light">{executions.data?.length ?? 0}</Badge>
        </Group>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>ID</Table.Th>
              <Table.Th>Project</Table.Th>
              <Table.Th>Article</Table.Th>
              <Table.Th>Task</Table.Th>
              <Table.Th>Provider / model</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Tokens</Table.Th>
              <Table.Th>Created</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(executions.data ?? []).map((execution) => {
              const usage = execution.usage as { total_tokens?: number | null } | null;
              return (
                <Table.Tr key={execution.id}>
                  <Table.Td>{execution.id}</Table.Td>
                  <Table.Td>{execution.project_id}</Table.Td>
                  <Table.Td>
                    {execution.article_id != null ? articleLabel(String(execution.article_id)) : "—"}
                  </Table.Td>
                  <Table.Td>{titleCase(execution.task_type)}</Table.Td>
                  <Table.Td>{execution.provider} / {execution.model_identifier}</Table.Td>
                  <Table.Td><StatusBadge status={execution.status} /></Table.Td>
                  <Table.Td>{formatTokens(usage?.total_tokens ?? null)}</Table.Td>
                  <Table.Td>{formatDate(execution.created_at)}</Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={700}>{label}</Text>
      <Text fw={700} fz={20}>{value}</Text>
    </Card>
  );
}

function BucketTable({
  rows,
  label,
}: {
  rows: UsageBucket[];
  label?: (key: string) => string;
}) {
  if (rows.length === 0) {
    return <Text size="sm" c="dimmed">No usage recorded.</Text>;
  }
  return (
    <Table striped>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Key</Table.Th>
          <Table.Th>Executions</Table.Th>
          <Table.Th>Tokens</Table.Th>
          <Table.Th>Est. cost</Table.Th>
          <Table.Th>Source</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row) => (
          <Table.Tr key={row.key}>
            <Table.Td>{label ? label(row.key) : titleCase(row.key)}</Table.Td>
            <Table.Td>{row.executions}</Table.Td>
            <Table.Td>{formatTokens(row.total_tokens)}</Table.Td>
            <Table.Td>{formatCost(row.estimated_cost)}</Table.Td>
            <Table.Td>
              <Text size="xs" c="dimmed">
                {row.reported_executions} reported / {row.unavailable_executions} unavailable
              </Text>
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}
