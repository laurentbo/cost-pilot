import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, redirect } from "@tanstack/react-router";
import { useState } from "react";

import {
  createCredit,
  createSubscription,
  deleteSubscription,
  listCredits,
  listRecommendations,
  listScanRuns,
  listSubscriptions,
  reviewRecommendation,
  startAnalysis,
  startGmailScan,
} from "@/api/generated";
import { unwrap } from "@/api/unwrap";
import { useAppName } from "@/app-name";

const PERIODS_PER_YEAR: Record<string, number> = {
  weekly: 52,
  monthly: 12,
  quarterly: 4,
  yearly: 1,
  one_shot: 0,
  unknown: 0,
};

const euros = (cents: number) =>
  new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" }).format(cents / 100);

const monthlyCents = (amountCents: number, periodicity: string) => {
  const perYear = amountCents * (PERIODS_PER_YEAR[periodicity] ?? 0);
  return perYear === 0 ? 0 : Math.round(perYear / 12);
};

const SCOPE_BADGE: Record<string, string> = {
  pro: "bg-blue-100 text-blue-800",
  perso: "bg-emerald-100 text-emerald-800",
  unknown: "bg-slate-100 text-slate-600",
};

const STATUS_COLOR: Record<string, string> = {
  running: "text-amber-600",
  done: "text-emerald-600",
  failed: "text-red-600",
  new: "bg-amber-100 text-amber-800",
  accepted: "bg-emerald-100 text-emerald-800",
  rejected: "bg-slate-100 text-slate-500",
};

const Card = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
    <h2 className="mb-3 text-lg font-semibold">{title}</h2>
    {children}
  </section>
);

const inputClass =
  "w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-blue-500 focus:outline-none";

type Subscription = Awaited<ReturnType<typeof fetchSubscriptions>>[number];
type Credit = Awaited<ReturnType<typeof fetchCredits>>[number];
type Recommendation = Awaited<ReturnType<typeof fetchRecommendations>>[number];
type ScanRun = Awaited<ReturnType<typeof fetchRuns>>[number];

const fetchSubscriptions = () => unwrap(listSubscriptions());
const fetchCredits = () => unwrap(listCredits());
const fetchRecommendations = () => unwrap(listRecommendations());
const fetchRuns = () => unwrap(listScanRuns());

const Dashboard = () => {
  const appName = useAppName();
  const queryClient = useQueryClient();
  const [showSubForm, setShowSubForm] = useState(false);
  const [showCreditForm, setShowCreditForm] = useState(false);

  const subscriptions = useQuery({ queryKey: ["subscriptions"], queryFn: fetchSubscriptions });
  const credits = useQuery({ queryKey: ["credits"], queryFn: fetchCredits });
  const recommendations = useQuery({ queryKey: ["recommendations"], queryFn: fetchRecommendations });
  const runs = useQuery({ queryKey: ["runs"], queryFn: fetchRuns, refetchInterval: 5000 });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
    void queryClient.invalidateQueries({ queryKey: ["credits"] });
    void queryClient.invalidateQueries({ queryKey: ["recommendations"] });
    void queryClient.invalidateQueries({ queryKey: ["runs"] });
  };

  const scan = useMutation({ mutationFn: () => unwrap(startGmailScan({ body: {} })), onSuccess: invalidateAll });
  const analyze = useMutation({ mutationFn: () => unwrap(startAnalysis({ body: {} })), onSuccess: invalidateAll });
  const review = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      unwrap(reviewRecommendation({ path: { row_id: id }, body: { status } })),
    onSuccess: invalidateAll,
  });
  const removeSubscription = useMutation({
    mutationFn: (id: string) => unwrap(deleteSubscription({ path: { row_id: id } })),
    onSuccess: invalidateAll,
  });

  const subs = subscriptions.data ?? [];
  const creditsList = credits.data ?? [];
  const recos = recommendations.data ?? [];
  const runsList = runs.data ?? [];

  const monthlySubs = subs
    .filter((s) => s.status !== "cancelled")
    .reduce((sum, s) => sum + monthlyCents(s.amount_cents, s.periodicity), 0);
  const monthlyCredits = creditsList.reduce((sum, c) => sum + (c.monthly_payment_cents ?? 0), 0);
  const potentialSavings = recos
    .filter((r) => r.status === "new" || r.status === "accepted")
    .reduce((sum, r) => sum + r.estimated_savings_cents, 0);
  const lastScan = runsList.find((r) => r.kind === "gmail_scan");
  const lastAnalysis = runsList.find((r) => r.kind === "analysis");

  return (
    <main className="mx-auto flex min-h-full max-w-5xl flex-col gap-6 p-8">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-3xl font-semibold">{appName}</h1>
        <p className="text-sm text-slate-500">Abonnements et crédits, pro et perso</p>
      </header>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Stat label="Abonnements / mois" value={euros(monthlySubs)} />
        <Stat label="Crédits / mois" value={euros(monthlyCredits)} />
        <Stat label="Économies possibles / an" value={euros(potentialSavings)} highlight />
        <Stat label="Lignes d'inventaire" value={String(subs.length + creditsList.length)} />
      </div>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => scan.mutate()}
          disabled={scan.isPending}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {scan.isPending ? "Scan lancé…" : "Scanner mes emails"}
        </button>
        <button
          type="button"
          onClick={() => analyze.mutate()}
          disabled={analyze.isPending}
          className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-900 disabled:opacity-50"
        >
          {analyze.isPending ? "Analyse lancée…" : "Analyser les optimisations"}
        </button>
      </div>

      {scan.error instanceof Error && <p className="text-sm text-red-600">{scan.error.message}</p>}
      {analyze.error instanceof Error && <p className="text-sm text-red-600">{analyze.error.message}</p>}

      {lastScan && (
        <p className="text-sm text-slate-500">
          Dernier scan : {lastScan.status === "running" ? "en cours…" : `${lastScan.emails_scanned} emails lus`}
          {lastScan.error ? ` — ${lastScan.error}` : ""}
        </p>
      )}
      {lastAnalysis && (
        <p className="text-sm text-slate-500">
          Dernière analyse : {lastAnalysis.status === "running" ? "en cours…" : `${lastAnalysis.recommendations_found} recommandations`}
          {lastAnalysis.error ? ` — ${lastAnalysis.error}` : ""}
        </p>
      )}

      <Card
        title={
          <span className="flex items-center justify-between">
            Abonnements ({subs.length})
            <button
              type="button"
              onClick={() => setShowSubForm((v) => !v)}
              className="text-sm font-normal text-blue-600 hover:underline"
            >
              {showSubForm ? "Fermer" : "+ Ajouter"}
            </button>
          </span>
        }
      >
        {showSubForm && <SubscriptionForm onDone={() => { setShowSubForm(false); invalidateAll(); }} />}
        {subs.length === 0 ? (
          <Empty text="Aucun abonnement. Lancez un scan ou ajoutez-en un à la main." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {subs.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                <div className="min-w-0">
                  <p className="truncate font-medium">
                    {s.vendor} <span className="font-normal text-slate-500">— {s.service_name}</span>
                  </p>
                  <p className="text-xs text-slate-500">
                    {euros(s.amount_cents)} / {s.periodicity} · {s.category}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className={`rounded px-2 py-0.5 text-xs ${SCOPE_BADGE[s.scope] ?? SCOPE_BADGE.unknown}`}>
                    {s.scope}
                  </span>
                  {s.source === "manual" && (
                    <button
                      type="button"
                      onClick={() => removeSubscription.mutate(s.id)}
                      className="text-xs text-red-500 hover:underline"
                    >
                      supprimer
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card
        title={
          <span className="flex items-center justify-between">
            Crédits ({creditsList.length})
            <button
              type="button"
              onClick={() => setShowCreditForm((v) => !v)}
              className="text-sm font-normal text-blue-600 hover:underline"
            >
              {showCreditForm ? "Fermer" : "+ Ajouter"}
            </button>
          </span>
        }
      >
        {showCreditForm && <CreditForm onDone={() => { setShowCreditForm(false); invalidateAll(); }} />}
        {creditsList.length === 0 ? (
          <Empty text="Aucun crédit. Les emails révèlent rarement les crédits bancaires : ajoutez-les à la main." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {creditsList.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                <div className="min-w-0">
                  <p className="truncate font-medium">
                    {c.name} <span className="font-normal text-slate-500">— {c.provider || c.kind}</span>
                  </p>
                  <p className="text-xs text-slate-500">
                    {c.kind === "loan"
                      ? `Mensualité ${euros(c.monthly_payment_cents ?? 0)} · reste ${euros(c.remaining_principal_cents ?? 0)}`
                      : `Solde ${euros(c.balance_cents ?? 0)} · consommé ${euros(c.used_cents ?? 0)}`}
                  </p>
                </div>
                <span className={`rounded px-2 py-0.5 text-xs ${SCOPE_BADGE[c.scope] ?? SCOPE_BADGE.unknown}`}>
                  {c.scope}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title={`Optimisations proposées (${recos.filter((r) => r.status === "new").length} à examiner)`}>
        {recos.length === 0 ? (
          <Empty text="Lancez « Analyser les optimisations » une fois l'inventaire rempli." />
        ) : (
          <ul className="flex flex-col gap-3">
            {recos.map((r) => (
              <li key={r.id} className="rounded-lg border border-slate-200 p-3 text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="font-medium">{r.title}</p>
                  <p className="font-semibold text-emerald-700">− {euros(r.estimated_savings_cents)}/an</p>
                </div>
                <p className="mt-1 text-slate-600">{r.rationale}</p>
                <div className="mt-2 flex items-center gap-2">
                  <span className={`rounded px-2 py-0.5 text-xs ${STATUS_COLOR[r.confidence] ?? "bg-slate-100"}`}>
                    confiance {r.confidence}
                  </span>
                  <span className={`rounded px-2 py-0.5 text-xs ${STATUS_COLOR[r.status] ?? "bg-slate-100"}`}>
                    {r.status}
                  </span>
                  {r.status === "new" && (
                    <>
                      <button
                        type="button"
                        onClick={() => review.mutate({ id: r.id, status: "accepted" })}
                        className="text-xs text-emerald-600 hover:underline"
                      >
                        accepter
                      </button>
                      <button
                        type="button"
                        onClick={() => review.mutate({ id: r.id, status: "rejected" })}
                        className="text-xs text-red-500 hover:underline"
                      >
                        rejeter
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Historique des exécutions">
        {runsList.length === 0 ? (
          <Empty text="Aucune exécution pour l'instant." />
        ) : (
          <ul className="divide-y divide-slate-100 text-sm">
            {runsList.map((run) => (
              <li key={run.id} className="flex items-center justify-between py-2">
                <span>
                  {run.kind === "gmail_scan" ? "Scan emails" : "Analyse"} ·{" "}
                  {new Date(run.created_at).toLocaleString("fr-FR")}
                </span>
                <span className={STATUS_COLOR[run.status] ?? ""}>{run.status}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </main>
  );
};

const Stat = ({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) => (
  <div className={`rounded-xl border p-4 shadow-sm ${highlight ? "border-emerald-300 bg-emerald-50" : "border-slate-200 bg-white"}`}>
    <p className="text-xs text-slate-500">{label}</p>
    <p className={`text-xl font-semibold ${highlight ? "text-emerald-700" : ""}`}>{value}</p>
  </div>
);

const Empty = ({ text }: { text: string }) => <p className="py-4 text-sm text-slate-400">{text}</p>;

const SubscriptionForm = ({ onDone }: { onDone: () => void }) => {
  const [form, setForm] = useState({
    vendor: "",
    service_name: "",
    amount: "",
    periodicity: "monthly",
    scope: "perso",
    category: "saas",
  });
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(
        createSubscription({
          body: {
            vendor: form.vendor,
            service_name: form.service_name,
            amount_cents: Math.round(Number(form.amount.replace(",", ".")) * 100) || 0,
            periodicity: form.periodicity,
            scope: form.scope,
            category: form.category,
          },
        }),
      ),
    onSuccess: onDone,
  });

  return (
    <form
      className="mb-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-3"
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
    >
      <input className={inputClass} placeholder="Fournisseur" required value={form.vendor} onChange={(e) => setForm({ ...form, vendor: e.target.value })} />
      <input className={inputClass} placeholder="Service / offre" required value={form.service_name} onChange={(e) => setForm({ ...form, service_name: e.target.value })} />
      <input className={inputClass} placeholder="Montant (€)" inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
      <select className={inputClass} value={form.periodicity} onChange={(e) => setForm({ ...form, periodicity: e.target.value })}>
        <option value="weekly">par semaine</option>
        <option value="monthly">par mois</option>
        <option value="quarterly">par trimestre</option>
        <option value="yearly">par an</option>
        <option value="one_shot">ponctuel</option>
      </select>
      <select className={inputClass} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
        <option value="perso">perso</option>
        <option value="pro">pro</option>
      </select>
      <button type="submit" disabled={mutation.isPending} className="rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white disabled:opacity-50">
        Ajouter
      </button>
      {mutation.error instanceof Error && <p className="col-span-full text-xs text-red-600">{mutation.error.message}</p>}
    </form>
  );
};

const CreditForm = ({ onDone }: { onDone: () => void }) => {
  const [form, setForm] = useState({
    kind: "loan",
    name: "",
    provider: "",
    scope: "perso",
    monthly_payment: "",
    remaining: "",
    balance: "",
  });
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(
        createCredit({
          body: {
            kind: form.kind,
            name: form.name,
            provider: form.provider,
            scope: form.scope,
            monthly_payment_cents: Math.round(Number(form.monthly_payment.replace(",", ".")) * 100) || null,
            remaining_principal_cents: Math.round(Number(form.remaining.replace(",", ".")) * 100) || null,
            balance_cents: Math.round(Number(form.balance.replace(",", ".")) * 100) || null,
          },
        }),
      ),
    onSuccess: onDone,
  });

  return (
    <form
      className="mb-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-4"
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
    >
      <select className={inputClass} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
        <option value="loan">crédit bancaire</option>
        <option value="prepaid">crédit prépayé</option>
      </select>
      <input className={inputClass} placeholder="Nom" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      <input className={inputClass} placeholder="Établissement" value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })} />
      <select className={inputClass} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
        <option value="perso">perso</option>
        <option value="pro">pro</option>
      </select>
      {form.kind === "loan" ? (
        <>
          <input className={inputClass} placeholder="Mensualité (€)" inputMode="decimal" value={form.monthly_payment} onChange={(e) => setForm({ ...form, monthly_payment: e.target.value })} />
          <input className={inputClass} placeholder="Capital restant (€)" inputMode="decimal" value={form.remaining} onChange={(e) => setForm({ ...form, remaining: e.target.value })} />
        </>
      ) : (
        <input className={inputClass} placeholder="Solde (€)" inputMode="decimal" value={form.balance} onChange={(e) => setForm({ ...form, balance: e.target.value })} />
      )}
      <button type="submit" disabled={mutation.isPending} className="rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white disabled:opacity-50">
        Ajouter
      </button>
      {mutation.error instanceof Error && <p className="col-span-full text-xs text-red-600">{mutation.error.message}</p>}
    </form>
  );
};

export const Route = createFileRoute("/")({
  beforeLoad: ({ context }) => {
    const to = context.landingPath();

    if (to !== undefined && to !== "" && to !== "/") {
      // oxlint-disable-next-line typescript/only-throw-error -- TanStack Router's redirect is thrown, by design
      throw redirect({ href: to });
    }
  },
  component: Dashboard,
});
