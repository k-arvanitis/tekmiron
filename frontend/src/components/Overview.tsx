import { useEffect, useState } from "react"
import { Bar, BarChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { seconds, share, usd, type Overview as Data } from "@/lib/admin"
import { api } from "@/lib/api"

const RANGES = [7, 30, 90]

// The theme's chart colours are all grey, so the series get their own.
const BLUE = "oklch(0.68 0.14 250)"
const GREEN = "oklch(0.7 0.13 160)"

const latencyConfig = {
  latency_p50: { label: "Typical answer", color: BLUE },
} satisfies ChartConfig
const costConfig = { cost_p50: { label: "Median per answer", color: GREEN } } satisfies ChartConfig
const turnsConfig = { turns: { label: "Turns", color: BLUE } } satisfies ChartConfig

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <Card size="sm">
      <CardContent>
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className="text-xl font-semibold">{value}</div>
      </CardContent>
    </Card>
  )
}

function Chart({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {note && <CardDescription>{note}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}

const shortDay = (d: string) => d.slice(5)

export default function Overview() {
  const [days, setDays] = useState(7)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api(`/v1/admin/overview?days=${days}`)
      .then((r) => r.json())
      .then((d) => {
        setData(d)
        setError(null)
      })
      .catch((e: Error) => setError(e.message))
  }, [days])

  const t = data?.total
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
      <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
        <TabsList>
          {RANGES.map((r) => (
            <TabsTrigger key={r} value={String(r)}>
              Last {r} days
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>Could not load: {error}</AlertDescription>
        </Alert>
      )}
      {!data && !error && <Skeleton className="h-64" />}
      {t && t.turns === 0 && (
        <p className="text-sm text-muted-foreground">No turns in this period.</p>
      )}
      {data && t && t.turns > 0 && (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            <Tile label="Questions asked" value={String(t.turns)} />
            <Tile label="Active users" value={String(t.users)} />
            <Tile label="Questions per user" value={(t.turns / t.users).toFixed(1)} />
            <Tile label="No answer found" value={share(t.abstained, t.turns)} />
            <Tile label="Failed" value={share(t.failed, t.turns)} />
            <Tile label="Typical time" value={seconds(t.latency_p50)} />
            <Tile label="Slow cases (1 in 20)" value={seconds(t.latency_p95)} />
            <Tile label="Median cost" value={usd(t.cost_p50)} />
            <Tile label="Total cost" value={usd(t.cost_total)} />
            <Tile label="Answers with unsupported claims" value={share(t.unsupported, t.answered)} />
          </div>
          <div className="grid gap-3 lg:grid-cols-3">
            <Chart
              title="Time to answer (seconds)"
              note="How long a usual answer takes: half of the answers are faster than the line."
            >
              <ChartContainer config={latencyConfig} className="h-60 w-full">
                <LineChart data={data.days}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} />
                  <YAxis width={32} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <ChartLegend content={<ChartLegendContent />} />
                  <Line dataKey="latency_p50" stroke="var(--color-latency_p50)" dot />
                </LineChart>
              </ChartContainer>
            </Chart>
            <Chart title="Cost per answer (USD)">
              <ChartContainer config={costConfig} className="h-60 w-full">
                <LineChart data={data.days}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} />
                  <YAxis width={60} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <Line dataKey="cost_p50" stroke="var(--color-cost_p50)" dot />
                </LineChart>
              </ChartContainer>
            </Chart>
            <Chart title="Questions per day">
              <ChartContainer config={turnsConfig} className="h-60 w-full">
                <BarChart data={data.days}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} />
                  <YAxis width={32} allowDecimals={false} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <Bar dataKey="turns" fill="var(--color-turns)" radius={3} />
                </BarChart>
              </ChartContainer>
            </Chart>
          </div>
        </>
      )}
    </div>
  )
}
