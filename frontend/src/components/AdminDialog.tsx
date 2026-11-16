import { useEffect, useState } from "react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  isFailure,
  seconds,
  statusLabel,
  usd,
  when,
  type ErrorDay,
  type Turn,
} from "@/lib/admin"
import { api } from "@/lib/api"

// One tab per admin endpoint; the numbers (14 days, 20 rows, 3 searches) are in config.py.
const TABS = [
  {
    id: "errors",
    label: "Errors",
    path: "/v1/admin/errors",
    hint: "Turns that failed, per day, for the last 14 days.",
    empty: "No errors in the last 14 days.",
  },
  {
    id: "failures",
    label: "Latest failures",
    path: "/v1/admin/failures",
    hint: "The 20 most recent turns that ended in an error.",
    empty: "No failed turns yet.",
  },
  {
    id: "slowest",
    label: "Slowest",
    path: "/v1/admin/slowest?by=latency_s",
    hint: "The 20 turns that took the longest.",
    empty: "No turns recorded yet.",
  },
  {
    id: "expensive",
    label: "Most expensive",
    path: "/v1/admin/slowest?by=cost_usd",
    hint: "The 20 turns that cost the most.",
    empty: "No turns recorded yet.",
  },
  {
    id: "flagged",
    label: "Flagged",
    path: "/v1/admin/flagged",
    hint: "Answers with a sentence the sources do not support, or with 3 or more searches.",
    empty: "No flagged answers.",
  },
]

function StatusBadge({ status }: { status: string }) {
  const variant = isFailure(status)
    ? "destructive"
    : status === "answered"
      ? "secondary"
      : "outline"
  return <Badge variant={variant}>{statusLabel(status)}</Badge>
}

function ErrorTable({ rows }: { rows: ErrorDay[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Day</TableHead>
          <TableHead>What happened</TableHead>
          <TableHead>Error type</TableHead>
          <TableHead className="text-right">Turns</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.day + r.status + r.error_type}>
            <TableCell>{r.day}</TableCell>
            <TableCell>
              <StatusBadge status={r.status} />
            </TableCell>
            <TableCell className="text-muted-foreground">
              {r.error_type}
            </TableCell>
            <TableCell className="text-right">{r.turns}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

// The error, or how many answer sentences the check did not find in the sources
// (a count only: the sentences are answer text and stay out of this page).
function detail(t: Turn) {
  if (t.error_type)
    return t.error_type + (t.error_detail ? ": " + t.error_detail : "")
  if (t.unsupported?.length)
    return t.unsupported.length + " unsupported sentence(s)"
  return ""
}

function TurnTable({ rows }: { rows: Turn[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>When</TableHead>
          <TableHead>What happened</TableHead>
          <TableHead className="text-right">Time</TableHead>
          <TableHead className="text-right">Cost</TableHead>
          <TableHead className="text-right">Searches</TableHead>
          <TableHead>User</TableHead>
          <TableHead>Details</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((t) => (
          <TableRow key={t.id}>
            <TableCell className="whitespace-nowrap">
              {when(t.created_at)}
            </TableCell>
            <TableCell>
              <StatusBadge status={t.status} />
            </TableCell>
            <TableCell className="text-right">{seconds(t.latency_s)}</TableCell>
            <TableCell className="text-right">{usd(t.cost_usd)}</TableCell>
            <TableCell className="text-right">{t.search_calls ?? "–"}</TableCell>
            <TableCell className="font-mono text-xs text-muted-foreground">
              {t.user_id.slice(0, 8)}
            </TableCell>
            <TableCell
              className="max-w-xs truncate text-muted-foreground"
              title={detail(t)}
            >
              {detail(t)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

// Loads its endpoint when its tab is opened (inactive tabs are not rendered).
function Panel({ tab }: { tab: (typeof TABS)[number] }) {
  const [rows, setRows] = useState<unknown[] | null>(null) // null until loaded
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api(tab.path)
      .then((r) => r.json())
      .then(setRows)
      .catch((e: Error) => setError(e.message))
  }, [tab.path])

  return (
    <Card className="min-h-0 flex-1 overflow-y-auto">
      <CardHeader>
        <CardTitle>{tab.label}</CardTitle>
        <CardDescription>{tab.hint}</CardDescription>
      </CardHeader>
      <CardContent>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>Could not load: {error}</AlertDescription>
          </Alert>
        )}
        {!rows && !error && (
          <div className="flex flex-col gap-2">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-9" />
            ))}
          </div>
        )}
        {rows?.length === 0 && (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{tab.empty}</EmptyTitle>
              <EmptyDescription>
                Rows appear here as people chat.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
        {rows && rows.length > 0 && tab.id === "errors" && (
          <ErrorTable rows={rows as ErrorDay[]} />
        )}
        {rows && rows.length > 0 && tab.id !== "errors" && (
          <TurnTable rows={rows as Turn[]} />
        )}
      </CardContent>
    </Card>
  )
}

export function AdminDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[85svh] flex-col sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>Answer metrics</DialogTitle>
          <DialogDescription>
            One row per chat turn: how long it took, what it cost and how it
            ended. Question and answer text are not shown here.
          </DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="errors" className="flex min-h-0 flex-1 flex-col">
          <TabsList>
            {TABS.map((t) => (
              <TabsTrigger key={t.id} value={t.id}>
                {t.label}
              </TabsTrigger>
            ))}
          </TabsList>
          {TABS.map((t) => (
            <TabsContent
              key={t.id}
              value={t.id}
              className="flex min-h-0 flex-1 flex-col"
            >
              <Panel tab={t} />
            </TabsContent>
          ))}
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
