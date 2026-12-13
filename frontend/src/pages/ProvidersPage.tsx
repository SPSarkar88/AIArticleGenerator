import { Fragment, useEffect, useMemo, useState } from "react";
import {
  Accordion,
  Alert,
  Autocomplete,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  NumberInput,
  PasswordInput,
  ScrollArea,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Tabs,
  Text,
  Textarea,
  TextInput,
  Title,
  Tooltip,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconAdjustments,
  IconCheck,
  IconCloudDownload,
  IconEdit,
  IconInfoCircle,
  IconKey,
  IconPlus,
  IconRefresh,
  IconTrash,
  IconWifi,
} from "@tabler/icons-react";
import { api } from "../api/client";
import type {
  AIModel,
  Provider,
  ProviderKind,
  ProviderTestResult,
  TaskModelConfig,
  TaskType,
} from "../api/types";
import { TASK_TYPES } from "../api/types";
import { notifyError, StatusBadge } from "../components/Feedback";
import { useApi } from "../lib/useApi";
import { TASK_LABELS, formatCost, titleCase } from "../lib/format";

const KINDS: ProviderKind[] = ["ollama", "openrouter", "anthropic", "openai", "google"];

function isFreeModel(model: AIModel): boolean {
  if (model.model_id.toLowerCase().includes(":free")) return true;
  const inputCost = model.input_cost_per_million ?? 0;
  const outputCost = model.output_cost_per_million ?? 0;
  return inputCost === 0 && outputCost === 0;
}

const EMPTY_PROVIDER = {
  name: "",
  kind: "ollama" as ProviderKind,
  base_url: "http://localhost:11434",
  api_key: "",
  notes: "",
  enabled: true,
};

export function ProvidersPage() {
  const providersQuery = useApi(() => api.providers.list(), []);
  const defaultsQuery = useApi(() => api.providers.defaults(), []);
  const modelsQuery = useApi(() => api.providers.models(), []);
  const configsQuery = useApi(() => api.providers.taskModels(), []);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Provider | null>(null);
  const [form, setForm] = useState(EMPTY_PROVIDER);
  const [busy, setBusy] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<number, ProviderTestResult>>({});
  const [deleteTarget, setDeleteTarget] = useState<Provider | null>(null);
  const [tab, setTab] = useState<string | null>("routing");

  const defaults = defaultsQuery.data ?? [];
  const providers = providersQuery.data ?? [];
  const models = modelsQuery.data ?? [];
  const configs = configsQuery.data ?? [];
  const configMap = useMemo(() => {
    const map = new Map<string, TaskModelConfig>();
    for (const config of configs) map.set(config.task_type, config);
    return map;
  }, [configs]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_PROVIDER);
    setModalOpen(true);
  }

  function openEdit(provider: Provider) {
    setEditing(provider);
    setForm({
      name: provider.name,
      kind: provider.kind,
      base_url: provider.base_url,
      api_key: "",
      notes: provider.notes,
      enabled: provider.enabled,
    });
    setModalOpen(true);
  }

  function chooseKind(kind: string | null) {
    if (!kind) return;
    const match = defaults.find((item) => item.kind === kind);
    setForm((current) => ({ ...current, kind: kind as ProviderKind, base_url: match?.default_base_url ?? current.base_url }));
  }

  async function saveProvider() {
    if (!form.name.trim() || !form.base_url.trim()) {
      notifications.show({ title: "Missing fields", message: "Name and base URL are required.", color: "orange" });
      return;
    }
    setBusy("save");
    try {
      if (editing) {
        const updated = await api.providers.update(editing.id, {
          name: form.name,
          base_url: form.base_url,
          notes: form.notes,
          enabled: form.enabled,
          ...(form.api_key ? { api_key: form.api_key } : {}),
        });
        notifications.show({ title: "Provider updated", message: form.name, color: "green" });
        if (form.api_key) {
          await discoverQuietly(updated);
        }
      } else {
        const created = await api.providers.create({
          name: form.name,
          kind: form.kind,
          base_url: form.base_url,
          api_key: form.api_key || undefined,
          notes: form.notes,
          enabled: form.enabled,
        });
        notifications.show({ title: "Provider added", message: form.name, color: "green" });
        await discoverQuietly(created);
      }
      setModalOpen(false);
      await Promise.all([providersQuery.reload(), modelsQuery.reload()]);
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function discoverQuietly(provider: Provider) {
    // Fetch the provider's model list right away so the model identifier
    // dropdown is populated (for example immediately after adding Gemini).
    try {
      const discovered = await api.providers.discover(provider.id);
      if (discovered.length) {
        notifications.show({
          title: "Models discovered",
          message: `${discovered.length} model(s) available from ${provider.name}.`,
          color: "green",
        });
      }
    } catch {
      // Discovery needs a valid key and network access; the user can retry
      // with the Discover button without blocking provider creation.
    }
  }

  async function testConnection(provider: Provider) {
    setBusy(`test-${provider.id}`);
    try {
      const result = await api.providers.test({ provider_id: provider.id });
      setTestResults((current) => ({ ...current, [provider.id]: result }));
      notifications.show({
        title: result.ok ? "Connection OK" : "Connection failed",
        message: result.message,
        color: result.ok ? "green" : "red",
      });
      if (result.ok) {
        await discoverQuietly(provider);
        await modelsQuery.reload();
      }
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function discoverModels(provider: Provider) {
    setBusy(`discover-${provider.id}`);
    try {
      const discovered = await api.providers.discover(provider.id);
      notifications.show({
        title: "Models discovered",
        message: `${discovered.length} model(s) available from ${provider.name}.`,
        color: "green",
      });
      await modelsQuery.reload();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function deleteProvider() {
    if (!deleteTarget) return;
    setBusy("delete");
    try {
      await api.providers.remove(deleteTarget.id);
      notifications.show({ title: "Provider removed", message: deleteTarget.name, color: "green" });
      setDeleteTarget(null);
      await Promise.all([providersQuery.reload(), modelsQuery.reload(), configsQuery.reload()]);
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (providersQuery.loading && !providersQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Providers & model routing</Title>
          <Text c="dimmed" size="sm">
            One provider can be assigned to each task. Credentials are encrypted server-side and never returned by the API.
          </Text>
        </div>
        <Group>
          <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={() => void Promise.all([providersQuery.reload(), modelsQuery.reload(), configsQuery.reload()])}>
            Refresh
          </Button>
          <Button leftSection={<IconPlus size={16} />} onClick={openCreate}>Add provider</Button>
        </Group>
      </Group>

      <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />}>
        <Text size="sm">
          Ollama is enabled by default for local use. OpenRouter, Anthropic, OpenAI, and Google require a key.
          A provider must be enabled before it can be assigned to a task. Task assignments are independent:
          prompt generation, writing, section regeneration, review, and safety classification can use different models.
        </Text>
      </Alert>

      <Tabs value={tab} onChange={setTab} keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="routing" leftSection={<IconAdjustments size={16} />}>
            Providers & task assignments
          </Tabs.Tab>
          <Tabs.Tab value="models" leftSection={<IconCloudDownload size={16} />}>
            Discovered models
            <Badge size="xs" variant="light" ml={6}>{models.length}</Badge>
          </Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="routing">
          <Stack>
            <SimpleGrid cols={{ base: 1, md: 2, xl: 3 }}>
              {providers.map((provider) => {
                const providerModels = models.filter((model) => model.provider_id === provider.id);
                const testResult = testResults[provider.id];
                return (
                  <Card key={provider.id} withBorder padding="lg">
                    <Group justify="space-between" mb="xs">
                      <Group>
                        <Title order={4}>{provider.name}</Title>
                        {provider.is_default && <Badge color="indigo" variant="light">Default</Badge>}
                      </Group>
                      <StatusBadge status={provider.enabled ? "success" : "pending"} />
                    </Group>
                    <Stack gap={4} mb="sm">
                      <Group gap={6}><Badge variant="outline">{titleCase(provider.kind)}</Badge><Text size="xs" c="dimmed">{provider.base_url}</Text></Group>
                      <Group gap={6}>
                        <IconKey size={14} />
                        <Text size="xs">{provider.has_api_key ? "API key stored (encrypted)" : "No API key stored"}</Text>
                      </Group>
                      {provider.notes && <Text size="xs" c="dimmed">{provider.notes}</Text>}
                    </Stack>
                    {testResult && (
                      <Alert color={testResult.ok ? "green" : "red"} variant="light" p="xs" mb="sm">
                        <Text size="xs">{testResult.message}</Text>
                        {testResult.latency_ms !== null && <Text size="xs" c="dimmed">{testResult.latency_ms} ms</Text>}
                      </Alert>
                    )}
                    <Group gap="xs">
                      <Button size="compact-sm" variant="light" leftSection={<IconWifi size={14} />} loading={busy === `test-${provider.id}`} onClick={() => void testConnection(provider)}>
                        Test
                      </Button>
                      <Button size="compact-sm" variant="light" leftSection={<IconCloudDownload size={14} />} loading={busy === `discover-${provider.id}`} onClick={() => void discoverModels(provider)}>
                        Discover
                      </Button>
                      <Tooltip label="Edit provider">
                        <Button size="compact-sm" variant="subtle" onClick={() => openEdit(provider)}><IconEdit size={14} /></Button>
                      </Tooltip>
                      <Tooltip label="Delete provider">
                        <Button size="compact-sm" variant="subtle" color="red" onClick={() => setDeleteTarget(provider)}><IconTrash size={14} /></Button>
                      </Tooltip>
                    </Group>
                    <Text size="xs" c="dimmed" mt="sm">{providerModels.length} discovered model(s)</Text>
                  </Card>
                );
              })}
            </SimpleGrid>

            <Card withBorder padding="lg">
              <Group justify="space-between" mb="sm">
                <div>
                  <Title order={4}>Task → model assignments</Title>
                  <Text size="sm" c="dimmed">Each task is resolved independently by the orchestrator.</Text>
                </div>
                <Badge variant="light">{configs.length} configured</Badge>
              </Group>
              <Accordion variant="separated">
                {TASK_TYPES.map((taskType) => (
                  <Accordion.Item key={taskType} value={taskType}>
                    <Accordion.Control>
                      <Group justify="space-between" pr="md">
                        <Group>
                          <Text fw={600}>{TASK_LABELS[taskType] ?? titleCase(taskType)}</Text>
                          {configMap.get(taskType) ? (
                            <Badge size="sm" variant="light" color="green">
                              {configMap.get(taskType)?.provider_name} / {configMap.get(taskType)?.model_identifier}
                            </Badge>
                          ) : (
                            <Badge size="sm" variant="light" color="gray">Not configured</Badge>
                          )}
                        </Group>
                      </Group>
                    </Accordion.Control>
                    <Accordion.Panel>
                      <TaskConfigEditor
                        taskType={taskType}
                        config={configMap.get(taskType)}
                        providers={providers}
                        models={models}
                        onSaved={() => void configsQuery.reload()}
                      />
                    </Accordion.Panel>
                  </Accordion.Item>
                ))}
              </Accordion>
            </Card>
          </Stack>
        </Tabs.Panel>

        <Tabs.Panel value="models">
          <Card withBorder padding="lg">
            <Group justify="space-between" mb="sm">
              <div>
                <Title order={4}>Discovered models</Title>
                <Text size="sm" c="dimmed">
                  Model identifiers returned by each provider. Assign them to tasks in the routing tab.
                </Text>
              </div>
              <Badge variant="light">{models.length} available</Badge>
            </Group>
            {models.length === 0 ? (
              <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />}>
                <Text size="sm">
                  No models discovered yet. Use Discover on an enabled provider, then refresh this tab.
                </Text>
              </Alert>
            ) : (
              <Table.ScrollContainer minWidth={760}>
                <Table striped highlightOnHover>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Provider</Table.Th>
                      <Table.Th>Model identifier</Table.Th>
                      <Table.Th>Name</Table.Th>
                      <Table.Th>Context</Table.Th>
                      <Table.Th>Input / output cost per 1M</Table.Th>
                      <Table.Th>State</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {models.map((model) => {
                      const provider = providers.find((item) => item.id === model.provider_id);
                      return (
                        <Table.Tr key={model.id}>
                          <Table.Td>{provider?.name ?? model.provider_id}</Table.Td>
                          <Table.Td><Text size="sm" ff="monospace">{model.model_id}</Text></Table.Td>
                          <Table.Td>{model.display_name || "—"}</Table.Td>
                          <Table.Td>{model.context_window?.toLocaleString() ?? "—"}</Table.Td>
                          <Table.Td>
                            {model.input_cost_per_million === null && model.output_cost_per_million === null
                              ? "—"
                              : `${formatCost(model.input_cost_per_million)} / ${formatCost(model.output_cost_per_million)}`}
                          </Table.Td>
                          <Table.Td>
                            <StatusBadge status={model.enabled ? "success" : "pending"} />
                          </Table.Td>
                        </Table.Tr>
                      );
                    })}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            )}
          </Card>
        </Tabs.Panel>
      </Tabs>

      <Modal opened={modalOpen} onClose={() => setModalOpen(false)} title={editing ? "Edit provider" : "Add provider"} size="lg">
        <Stack>
          <TextInput
            label="Name"
            required
            value={form.name}
            onChange={(event) => setForm((current) => ({ ...current, name: event.currentTarget.value }))}
          />
          <SimpleGrid cols={2}>
            <Select
              label="Provider kind"
              data={KINDS.map((kind) => ({ value: kind, label: titleCase(kind) }))}
              value={form.kind}
              onChange={chooseKind}
              disabled={Boolean(editing)}
              allowDeselect={false}
            />
            <TextInput
              label="Base URL"
              required
              value={form.base_url}
              onChange={(event) => setForm((current) => ({ ...current, base_url: event.currentTarget.value }))}
            />
          </SimpleGrid>
          <PasswordInput
            label={editing ? "New API key (leave blank to keep current)" : "API key"}
            value={form.api_key}
            onChange={(event) => setForm((current) => ({ ...current, api_key: event.currentTarget.value }))}
          />
          <Textarea
            label="Notes"
            minRows={2}
            value={form.notes}
            onChange={(event) => setForm((current) => ({ ...current, notes: event.currentTarget.value }))}
          />
          <Switch
            label="Enabled"
            checked={form.enabled}
            onChange={(event) => setForm((current) => ({ ...current, enabled: event.currentTarget.checked }))}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button loading={busy === "save"} onClick={() => void saveProvider()}>{editing ? "Save" : "Add provider"}</Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete provider">
        <Text size="sm">
          Delete <b>{deleteTarget?.name}</b>? Providers assigned to tasks cannot be deleted until those assignments are removed.
        </Text>
        <Group justify="flex-end" mt="lg">
          <Button variant="default" onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button color="red" loading={busy === "delete"} onClick={() => void deleteProvider()}>Delete</Button>
        </Group>
      </Modal>
    </Stack>
  );
}

function TaskConfigEditor({
  taskType,
  config,
  providers,
  models,
  onSaved,
}: {
  taskType: TaskType;
  config?: TaskModelConfig;
  providers: Provider[];
  models: AIModel[];
  onSaved: () => void;
}) {
  const [providerId, setProviderId] = useState<string | null>(config ? String(config.provider_id) : null);
  const [modelId, setModelId] = useState(config?.model_identifier ?? "");
  const [systemInstructions, setSystemInstructions] = useState(config?.system_instructions ?? "");
  const [temperature, setTemperature] = useState<number | string>(config?.temperature ?? 0.4);
  const [maxTokens, setMaxTokens] = useState<number | string>(config?.max_output_tokens ?? 4000);
  const [retries, setRetries] = useState<number | string>(config?.max_retries ?? 2);
  const [busy, setBusy] = useState(false);
  const [modelFilter, setModelFilter] = useState("");

  useEffect(() => {
    setProviderId(config ? String(config.provider_id) : null);
    setModelId(config?.model_identifier ?? "");
    setSystemInstructions(config?.system_instructions ?? "");
    setTemperature(config?.temperature ?? 0.4);
    setMaxTokens(config?.max_output_tokens ?? 4000);
    setRetries(config?.max_retries ?? 2);
  }, [config]);

  useEffect(() => {
    setModelFilter("");
  }, [providerId]);

  const providerModels = models.filter((model) => String(model.provider_id) === providerId);
  const freeModels = providerModels.filter(isFreeModel);
  const premiumModels = providerModels.filter((model) => !isFreeModel(model));
  const filterText = modelFilter.trim().toLowerCase();
  const matchesFilter = (model: AIModel) =>
    !filterText ||
    model.model_id.toLowerCase().includes(filterText) ||
    model.display_name.toLowerCase().includes(filterText);
  const visibleFreeModels = freeModels.filter(matchesFilter);
  const visiblePremiumModels = premiumModels.filter(matchesFilter);
  const modelSuggestions = [
    ...(freeModels.length
      ? [{ group: `Free models (${freeModels.length})`, items: freeModels.map((model) => model.model_id) }]
      : []),
    ...(premiumModels.length
      ? [{ group: `Premium models (${premiumModels.length})`, items: premiumModels.map((model) => model.model_id) }]
      : []),
  ];
  const isCustomModel =
    Boolean(modelId) && !providerModels.some((model) => model.model_id === modelId);

  async function save() {
    if (!providerId || !modelId.trim()) {
      notifications.show({ title: "Provider and model required", message: "Choose a provider and enter a model identifier.", color: "orange" });
      return;
    }
    setBusy(true);
    try {
      await api.providers.upsertTaskModel({
        task_type: taskType,
        provider_id: Number(providerId),
        model_identifier: modelId.trim(),
        system_instructions: systemInstructions,
        temperature: typeof temperature === "number" ? temperature : Number(temperature),
        max_output_tokens: typeof maxTokens === "number" ? maxTokens : Number(maxTokens),
        max_retries: typeof retries === "number" ? retries : Number(retries),
      });
      notifications.show({ title: "Task assignment saved", message: TASK_LABELS[taskType] ?? titleCase(taskType), color: "green" });
      onSaved();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.providers.removeTaskModel(taskType);
      notifications.show({ title: "Assignment removed", message: TASK_LABELS[taskType] ?? titleCase(taskType), color: "green" });
      onSaved();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Stack>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <Select
          label="Provider"
          data={providers.map((provider) => ({
            value: String(provider.id),
            label: `${provider.name}${provider.enabled ? "" : " (disabled)"}`,
            disabled: !provider.enabled,
          }))}
          value={providerId}
          onChange={setProviderId}
          required
        />
        <Autocomplete
          label="Model identifier"
          description={
            providerModels.length
              ? `${providerModels.length} model identifier(s) available from this provider. Pick one below or type a custom id.`
              : "No discovered models for this provider yet. Run Discover and check the Discovered models tab."
          }
          data={modelSuggestions}
          value={modelId}
          onChange={setModelId}
          maxDropdownHeight={280}
          required
        />
      </SimpleGrid>

      <Stack gap={6}>
        <Group justify="space-between" align="flex-end">
          <div>
            <Text size="xs" fw={700} c="dimmed" tt="uppercase">
              Available model identifiers
            </Text>
            <Group gap={6} mt={4}>
              <Badge size="xs" color="green" variant="light">{freeModels.length} free</Badge>
              <Badge size="xs" color="grape" variant="light">{premiumModels.length} premium</Badge>
            </Group>
          </div>
          <Group gap="xs" align="flex-end">
            <TextInput
              size="xs"
              w={220}
              placeholder="Filter identifiers…"
              value={modelFilter}
              onChange={(event) => setModelFilter(event.currentTarget.value)}
              disabled={providerModels.length === 0}
            />
            {modelId && (
              <Button size="compact-xs" variant="subtle" onClick={() => setModelId("")}>
                Clear selection
              </Button>
            )}
          </Group>
        </Group>
        {providerModels.length === 0 ? (
          <Text size="xs" c="dimmed">
            Discover models for this provider to see the full identifier list here.
          </Text>
        ) : visibleFreeModels.length === 0 && visiblePremiumModels.length === 0 ? (
          <Text size="xs" c="dimmed">
            No identifiers match “{modelFilter}”. You can still save a custom identifier above.
          </Text>
        ) : (
          <ScrollArea.Autosize mah={280} type="auto" offsetScrollbars>
            <Table striped highlightOnHover withTableBorder fz="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Model identifier</Table.Th>
                  <Table.Th style={{ whiteSpace: "nowrap" }}>Context</Table.Th>
                  <Table.Th style={{ whiteSpace: "nowrap" }}>Cost per 1M</Table.Th>
                  <Table.Th w={96} />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {([
                  { key: "free", label: "Free models", color: "green", rows: visibleFreeModels },
                  { key: "premium", label: "Premium models", color: "grape", rows: visiblePremiumModels },
                ] as const)
                  .filter((group) => group.rows.length > 0)
                  .map((group) => (
                    <Fragment key={group.key}>
                      <Table.Tr>
                        <Table.Td colSpan={4} bg="var(--mantine-color-default-hover)">
                          <Group gap={8}>
                            <Badge size="xs" color={group.color} variant="light">{group.label}</Badge>
                            <Text size="xs" c="dimmed">
                              {group.rows.length} identifier{group.rows.length === 1 ? "" : "s"}
                              {group.key === "free" ? " · no cost per 1M tokens" : " · billed per 1M tokens"}
                            </Text>
                          </Group>
                        </Table.Td>
                      </Table.Tr>
                      {group.rows.map((model) => {
                        const selected = model.model_id === modelId;
                        return (
                          <Table.Tr key={model.id} bg={selected ? "indigo.0" : undefined}>
                            <Table.Td>
                              <Text size="xs" ff="monospace" fw={selected ? 700 : 400}>
                                {model.model_id}
                                {isFreeModel(model) && model.model_id.toLowerCase().includes(":free") && (
                                  <Badge size="xs" color="green" variant="light" ml={6}>free tier</Badge>
                                )}
                              </Text>
                              {model.display_name && model.display_name !== model.model_id && (
                                <Text size="xs" c="dimmed">{model.display_name}</Text>
                              )}
                            </Table.Td>
                            <Table.Td style={{ whiteSpace: "nowrap" }}>{model.context_window?.toLocaleString() ?? "—"}</Table.Td>
                            <Table.Td style={{ whiteSpace: "nowrap" }}>
                              {isFreeModel(model)
                                ? <Text size="xs" c="green.7" fw={600}>Free</Text>
                                : `${formatCost(model.input_cost_per_million)} / ${formatCost(model.output_cost_per_million)}`}
                            </Table.Td>
                            <Table.Td>
                              <Button
                                size="compact-xs"
                                variant={selected ? "filled" : "light"}
                                onClick={() => setModelId(model.model_id)}
                              >
                                {selected ? "Selected" : "Use"}
                              </Button>
                            </Table.Td>
                          </Table.Tr>
                        );
                      })}
                    </Fragment>
                  ))}
              </Table.Tbody>
            </Table>
          </ScrollArea.Autosize>
        )}
        {isCustomModel && providerModels.length > 0 && (
          <Text size="xs" c="orange">
            “{modelId}” is not in the discovered list for this provider. You can still save it as a custom identifier.
          </Text>
        )}
      </Stack>
      <Textarea
        label="System instructions"
        description="The mandatory safety suffix is always appended server-side."
        minRows={3}
        value={systemInstructions}
        onChange={(event) => setSystemInstructions(event.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <NumberInput
          label="Temperature"
          min={0}
          max={2}
          step={0.1}
          value={temperature}
          onChange={setTemperature}
        />
        <NumberInput
          label="Max output tokens"
          description={
            taskType === "article_writing"
              ? "Long articles are continued automatically when the model reaches this limit."
              : undefined
          }
          min={1}
          value={maxTokens}
          onChange={setMaxTokens}
        />
        <NumberInput
          label="Max retries"
          min={0}
          max={5}
          value={retries}
          onChange={setRetries}
        />
      </SimpleGrid>
      <Group justify="space-between">
        <Text size="xs" c="dimmed">
          Current: {config ? `${config.provider_name} / ${config.model_identifier}` : "not configured"}
        </Text>
        <Group>
          {config && <Button variant="subtle" color="red" leftSection={<IconTrash size={14} />} loading={busy} onClick={() => void remove()}>Remove</Button>}
          <Button leftSection={<IconCheck size={14} />} loading={busy} onClick={() => void save()}>Save assignment</Button>
        </Group>
      </Group>
    </Stack>
  );
}
