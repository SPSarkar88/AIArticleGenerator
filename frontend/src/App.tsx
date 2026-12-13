import {
  AppShell,
  Badge,
  Button,
  Group,
  Menu,
  Title,
  UnstyledButton,
} from "@mantine/core";
import {
  IconActivity,
  IconBook2,
  IconChartBar,
  IconCheck,
  IconChevronDown,
  IconLayoutGrid,
  IconShieldCheck,
  IconSettings,
} from "@tabler/icons-react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { DashboardPage } from "./pages/DashboardPage";
import { ProjectPage } from "./pages/project/ProjectPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { UsagePage } from "./pages/UsagePage";
import { SafetyPage } from "./pages/SafetyPage";
import { NotFoundPage } from "./pages/NotFoundPage";

const NAV_ITEMS = [
  { to: "/", label: "Projects", icon: IconBook2 },
  { to: "/usage", label: "Usage & cost", icon: IconChartBar },
  { to: "/settings", label: "Providers & models", icon: IconSettings },
  { to: "/safety", label: "Safety & evals", icon: IconShieldCheck },
];

function isActive(pathname: string, to: string): boolean {
  if (to === "/") {
    return pathname === "/" || pathname.startsWith("/projects");
  }
  return pathname.startsWith(to);
}

export function App() {
  const location = useLocation();

  return (
    <AppShell header={{ height: 64 }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <UnstyledButton component={Link} to="/" style={{ minWidth: 0 }}>
            <Group gap="xs" wrap="nowrap">
              <IconActivity size={26} color="var(--mantine-color-indigo-6)" />
              <Title order={4} lineClamp={1} fz={{ base: 16, sm: 22 }}>
                AI Editorial Workspace
              </Title>
            </Group>
          </UnstyledButton>
          <Group gap="sm" wrap="nowrap">
            <Badge variant="dot" color="teal" visibleFrom="md">
              Safety enforced server-side
            </Badge>
            <Menu position="bottom-end" width={240} shadow="md" withinPortal>
              <Menu.Target>
                <Button
                  variant="default"
                  leftSection={<IconLayoutGrid size={16} />}
                  rightSection={<IconChevronDown size={14} />}
                >
                  Workspace
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>Workspace</Menu.Label>
                {NAV_ITEMS.map((item) => {
                  const active = isActive(location.pathname, item.to);
                  return (
                    <Menu.Item
                      key={item.to}
                      component={NavLink}
                      to={item.to}
                      leftSection={<item.icon size={16} />}
                      rightSection={active ? <IconCheck size={14} /> : null}
                      fw={active ? 600 : undefined}
                      bg={active ? "indigo.0" : undefined}
                      c={active ? "indigo.7" : undefined}
                    >
                      {item.label}
                    </Menu.Item>
                  );
                })}
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Main>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/projects/:projectId" element={<ProjectPage />} />
          <Route path="/settings" element={<ProvidersPage />} />
          <Route path="/usage" element={<UsagePage />} />
          <Route path="/safety" element={<SafetyPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </AppShell.Main>
    </AppShell>
  );
}
