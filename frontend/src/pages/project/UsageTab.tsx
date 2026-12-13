import {
  Alert,
  Badge,
  Card,
  Grid,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Tabs,
  Text,
  Title,
} from "@mantine/core";
import { IconChartBar, IconInfoCircle } from "@tabler/icons-react";
import type { ReactNode } from "react";
import { api } from "../../api/client";
import type { Article, Project, UsageBucket, UsageSummary, UsageTotals } from "../../api/types";
import { StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatCost, formatDate, formatTokens, titleCase } from "../../lib/format";

export function UsageTab({ project, article }: { project: Project; article: Article | null }) {
  const articleUsage = useApi(
    () => (article ? api.usage.summary({ article_id: article.id }) : Promise.resolve(null)),
    [article?.id],
  );
  const projectUsage = useApi(
    () => api.usage.summary({ project_id: project.id }),
    [project.id],
  );
  const allUsage = useApi(() => api.usage.summary(), []);
  const executions = useApi(
    () => api.executions.list({ project_id: project.id, limit: 100 }),
    [project.id],
  );

  if (projectUsage.loading && !projectUsage.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  const articles = project.articles ?? [];
  const articleName = (key: string) => {
    if (key === "unassigned") return "Unassigned (project-level)";
    const match = articles.find((item) => String(item.id) === key);
    return match ? match.topic || match.title : `Article #${key}`;
  };
  const projectName = (key: string) => `Project #${key}`;

  return (
    <Stack>
      <Card withBorder padding="lg">
        <Group justify="space-between" mb="sm">
          <div>
            <Title order={4}>Token usage by scope</Title>
            <Text size="sm" c="dimmed">
              Input and output tokens are measured three ways: this article, this project, and across
              every project.
            </Text>
          </div>
          <Badge variant="light" leftSection={<IconChartBar size={12} />}>
            input / output
          </Badge>
        </Group>
        <Table striped highlightOnHover withTableBorder>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Scope</Table.Th>
              <Table.Th>Executions</Table.Th>
              <Table.Th>Input tokens</Table.Th>
              <Table.Th>Output tokens</Table.Th>
              <Table.Th>Total tokens</Table.Th>
              <Table.Th>Est. cost</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            <ScopeRow
              label={article ? article.topic || article.title : "Current article"}
              summary={articleUsage.data}
              loading={articleUsage.loading}
            />
            <ScopeRow label="This project" summary={projectUsage.data} loading={projectUsage.loading} />
            <ScopeRow label="All projects" summary={allUsage.data} loading={allUsage.loading} />
          </Table.Tbody>
        </Table>
      </Card>

      <Alert variant="light" color="blue" icon={<IconInfoCircle size={18} />}>
        <Text size="sm">
          {projectUsage.data?.note ?? "Missing token values are shown as null, never zero."}
        </Text>
      </Alert>

      <Tabs defaultValue="project" keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="article">By article</Tabs.Tab>
          <Tabs.Tab value="project">By project</Tabs.Tab>
          <Tabs.Tab value="all">All</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="article">
          {article ? (
            <SummaryPanel
              summary={articleUsage.data}
              loading={articleUsage.loading}
              title={article.topic || article.title}
              showTasks
            />
          ) : (
            <Text size="sm" c="dimmed">Select an article to see its token usage.</Text>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="project">
          <SummaryPanel
            summary={projectUsage.data}
            loading={projectUsage.loading}
            title={project.topic}
            showTasks
            extra={
              <Card withBorder padding="md">
                <Title order={5} mb="sm">Tokens by article in this project</Title>
                <BucketTable
                  rows={projectUsage.data?.by_article ?? []}
                  label={articleName}
                  empty="No article-level usage has been recorded for this project yet."
                />
              </Card>
            }
          />
        </Tabs.Panel>

        <Tabs.Panel value="all">
          <SummaryPanel
            summary={allUsage.data}
            loading={allUsage.loading}
            title="Every project"
            showTasks
            extra={
              <Grid gutter="lg">
                <Grid.Col span={{ base: 12, lg: 6 }}>
                  <Card withBorder padding="md">
                    <Title order={5} mb="sm">Tokens by project</Title>
                    <BucketTable
                      rows={allUsage.data?.by_project ?? []}
                      label={projectName}
                      empty="No project-level usage recorded yet."
                    />
                  </Card>
                </Grid.Col>
                <Grid.Col span={{ base: 12, lg: 6 }}>
                  <Card withBorder padding="md">
                    <Title order={5} mb="sm">Tokens by article</Title>
                    <BucketTable
                      rows={allUsage.data?.by_article ?? []}
                      label={articleName}
                      empty="No article-level usage recorded yet."
                    />
                  </Card>
                </Grid.Col>
              </Grid>
            }
          />
        </Tabs.Panel>
      </Tabs>

      <Card withBorder padding="md">
        <Group justify="space-between" mb="sm">
          <Title order={5}>Executions</Title>
          <Badge variant="light" leftSection={<IconChartBar size={12} />}>
            {executions.data?.length ?? 0}
          </Badge>
        </Group>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>ID</Table.Th>
              <Table.Th>Task</Table.Th>
              <Table.Th>Article</Table.Th>
              <Table.Th>Provider / model</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Tokens (in/out)</Table.Th>
              <Table.Th>Source</Table.Th>
              <Table.Th>Created</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(executions.data ?? []).map((execution) => {
              const usage = execution.usage as
                | { input_tokens?: number | null; output_tokens?: number | null; usage_source?: string; total_tokens?: number | null }
                | null;
              return (
                <Table.Tr key={execution.id}>
                  <Table.Td>{execution.id}</Table.Td>
                  <Table.Td>{titleCase(execution.task_type)}</Table.Td>
                  <Table.Td>
                    {execution.article_id != null ? articleName(String(execution.article_id)) : "—"}
                  </Table.Td>
                  <Table.Td>{execution.provider} / {execution.model_identifier}</Table.Td>
                  <Table.Td><StatusBadge status={execution.status} /></Table.Td>
                  <Table.Td>
                    {formatTokens(usage?.input_tokens ?? null)} / {formatTokens(usage?.output_tokens ?? null)}
                  </Table.Td>
                  <Table.Td>{usage?.usage_source ?? "unavailable"}</Table.Td>
                  <Table.Td>{formatDate(execution.created_at)}</Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
        {(executions.data ?? []).length === 0 && <Text size="sm" c="dimmed" mt="sm">No executions yet.</Text>}
      </Card>
    </Stack>
  );
}

function ScopeRow({
  label,
  summary,
  loading,
}: {
  label: string;
  summary: UsageSummary | null | undefined;
  loading: boolean;
}) {
  const totals = summary?.totals;
  return (
    <Table.Tr>
      <Table.Td>
        <Text size="sm" fw={600} lineClamp={1}>{label}</Text>
      </Table.Td>
      <Table.Td>{loading ? <Loader size="xs" /> : totals?.executions ?? 0}</Table.Td>
      <Table.Td>{formatTokens(totals?.input_tokens ?? null)}</Table.Td>
      <Table.Td>{formatTokens(totals?.output_tokens ?? null)}</Table.Td>
      <Table.Td>{formatTokens(totals?.total_tokens ?? null)}</Table.Td>
      <Table.Td>{formatCost(totals?.estimated_cost ?? null)}</Table.Td>
    </Table.Tr>
  );
}

function SummaryPanel({
  summary,
  loading,
  title,
  showTasks,
  extra,
}: {
  summary: UsageSummary | null | undefined;
  loading: boolean;
  title: string;
  showTasks?: boolean;
  extra?: ReactNode;
}) {
  if (loading && !summary) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }
  const totals: UsageTotals | undefined = summary?.totals;
  return (
    <Stack>
      <Card withBorder padding="md">
        <Group justify="space-between" mb="sm">
          <Title order={5}>{title}</Title>
          <Badge variant="light">{summary?.scope ?? "—"}</Badge>
        </Group>
        <SimpleGrid cols={{ base: 2, sm: 3, lg: 5 }}>
          <Metric label="Executions" value={totals?.executions ?? 0} />
          <Metric label="Input tokens" value={formatTokens(totals?.input_tokens ?? null)} />
          <Metric label="Output tokens" value={formatTokens(totals?.output_tokens ?? null)} />
          <Metric label="Total tokens" value={formatTokens(totals?.total_tokens ?? null)} />
          <Metric label="Estimated cost" value={formatCost(totals?.estimated_cost ?? null)} />
        </SimpleGrid>
        <SimpleGrid cols={{ base: 2, sm: 4 }} mt="sm">
          <Metric label="Failed" value={totals?.failed_executions ?? 0} />
          <Metric label="Retries" value={totals?.retried_executions ?? 0} />
          <Metric label="Reported" value={totals?.reported_executions ?? 0} hint="provider-reported" />
          <Metric label="Unavailable" value={totals?.unavailable_executions ?? 0} hint="no token data" />
        </SimpleGrid>
      </Card>

      {showTasks && (
        <Grid gutter="lg">
          <Grid.Col span={{ base: 12, lg: 6 }}>
            <Card withBorder padding="md">
              <Title order={5} mb="sm">By task</Title>
              <BucketTable
                rows={summary?.by_task ?? []}
                label={(key) => titleCase(key)}
                empty="No usage recorded."
              />
            </Card>
          </Grid.Col>
          <Grid.Col span={{ base: 12, lg: 6 }}>
            <Card withBorder padding="md">
              <Title order={5} mb="sm">By provider / model</Title>
              <Stack gap="sm">
                <BucketTable
                  rows={summary?.by_provider ?? []}
                  label={(key) => titleCase(key)}
                  empty="No provider usage recorded."
                />
                <BucketTable
                  rows={summary?.by_model ?? []}
                  label={(key) => key}
                  empty="No model usage recorded."
                />
              </Stack>
            </Card>
          </Grid.Col>
        </Grid>
      )}

      {extra}
    </Stack>
  );
}

function Metric({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={700}>{label}</Text>
      <Text fw={700} fz={20}>{value}</Text>
      {hint && <Text size="xs" c="dimmed">{hint}</Text>}
    </Card>
  );
}

function BucketTable({
  rows,
  label,
  empty,
}: {
  rows: UsageBucket[];
  label: (key: string) => string;
  empty: string;
}) {
  if (rows.length === 0) {
    return <Text size="sm" c="dimmed">{empty}</Text>;
  }
  return (
    <Table striped>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Key</Table.Th>
          <Table.Th>Executions</Table.Th>
          <Table.Th>Input</Table.Th>
          <Table.Th>Output</Table.Th>
          <Table.Th>Total</Table.Th>
          <Table.Th>Est. cost</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row) => (
          <Table.Tr key={row.key}>
            <Table.Td>{label(row.key)}</Table.Td>
            <Table.Td>{row.executions}</Table.Td>
            <Table.Td>{formatTokens(row.input_tokens)}</Table.Td>
            <Table.Td>{formatTokens(row.output_tokens)}</Table.Td>
            <Table.Td>{formatTokens(row.total_tokens)}</Table.Td>
            <Table.Td>{formatCost(row.estimated_cost)}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}
