import { ArrowRight, Check } from "lucide-react";
import Link from "next/link";

import { AUDIENCES, FAQ, FEATURES, STEPS } from "@/components/marketing/content";
import { ProductPreview } from "@/components/marketing/product-preview";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { DemoButton } from "@/components/demo/demo-button";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function LandingPage() {
  return (
    <>
      <Hero />
      <HowItWorks />
      <Features />
      <Audiences />
      <Faq />
      <FinalCta />
    </>
  );
}

function SectionHeading({
  id,
  eyebrow,
  title,
  description,
}: {
  id: string;
  eyebrow: string;
  title: string;
  description?: string;
}) {
  return (
    <div className="max-w-2xl">
      <p className="font-mono text-xs tracking-wider text-primary uppercase">{eyebrow}</p>
      <h2 id={id} className="mt-3 text-3xl font-semibold tracking-tight text-balance">
        {title}
      </h2>
      {description ? <p className="mt-3 text-muted-foreground">{description}</p> : null}
    </div>
  );
}

function Hero() {
  return (
    <section aria-labelledby="titulo-principal" className="relative overflow-hidden">
      {/* Retícula sutil: evoca papel cuadriculado sin recurrir a degradados */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 [background-image:linear-gradient(var(--border)_1px,transparent_1px),linear-gradient(90deg,var(--border)_1px,transparent_1px)] [mask-image:linear-gradient(to_bottom,black,transparent_75%)] [background-size:40px_40px] opacity-60"
      />
      <div className="relative mx-auto max-w-6xl px-4 pt-16 pb-20 sm:px-6 sm:pt-24">
        <div className="max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border bg-background px-3 py-1 text-xs text-muted-foreground">
            <span className="size-1.5 rounded-full bg-warning" aria-hidden="true" />
            Versión preliminar · algunas funciones están en desarrollo
          </p>
          <h1
            id="titulo-principal"
            className="mt-6 text-4xl font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl"
          >
            Convierte tus facturas en información útil, automáticamente.
          </h1>
          <p className="mt-6 max-w-2xl text-lg text-pretty text-muted-foreground">
            Finesba lee tus facturas en PDF o imagen, extrae sus datos, comprueba que las cuentas
            cuadran y te deja revisarlo todo antes de guardarlo. Pensado para autónomos y pequeñas
            empresas en España.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button asChild size="lg">
              <Link href="/registro">
                Crear cuenta gratis
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
            <DemoButton size="lg" variant="outline" />
          </div>
          <p className="mt-3 text-sm text-muted-foreground">
            La demo no pide datos: crea una cuenta temporal con 50 facturas ficticias que se borra
            en 24 horas.
          </p>
        </div>
        <div className="mt-14 sm:mt-16">
          <ProductPreview />
        </div>
      </div>
    </section>
  );
}

function HowItWorks() {
  return (
    <section
      id="como-funciona"
      aria-labelledby="titulo-como-funciona"
      className="scroll-mt-16 border-t bg-muted/40"
    >
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <SectionHeading
          id="titulo-como-funciona"
          eyebrow="Cómo funciona"
          title="De la factura al dato confirmado en cuatro pasos"
          description="Tú mantienes el control: nada se guarda como definitivo sin tu revisión."
        />
        <ol className="mt-12 grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => (
            <li key={step.title} className="bg-background p-6">
              <span className="font-mono text-sm text-primary">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h3 className="mt-4 font-medium">{step.title}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{step.description}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Features() {
  return (
    <section id="funciones" aria-labelledby="titulo-funciones" className="scroll-mt-16 border-t">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <SectionHeading
          id="titulo-funciones"
          eyebrow="Funciones"
          title="Lo que hace Finesba por ti"
          description="Indicamos el estado real de cada función mientras el producto está en desarrollo."
        />
        <ul className="mt-12 grid gap-x-10 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, description, status }) => (
            <li key={title} className="grid content-start gap-3">
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-lg border bg-card">
                  <Icon className="size-4 text-primary" aria-hidden="true" />
                </span>
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-[11px] font-medium",
                    status === "available"
                      ? "bg-success/12 text-success"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  {status === "available" ? "Disponible" : "En desarrollo"}
                </span>
              </div>
              <h3 className="font-medium">{title}</h3>
              <p className="text-sm text-muted-foreground">{description}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Audiences() {
  return (
    <section
      id="para-quien"
      aria-labelledby="titulo-para-quien"
      className="scroll-mt-16 border-t bg-foreground text-background dark:bg-card dark:text-foreground"
    >
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="max-w-2xl">
          <p className="font-mono text-xs tracking-wider uppercase opacity-70">Para quién</p>
          <h2 id="titulo-para-quien" className="mt-3 text-3xl font-semibold tracking-tight">
            Menos tiempo tecleando, más tiempo decidiendo
          </h2>
        </div>
        <div className="mt-12 grid gap-10 md:grid-cols-3">
          {AUDIENCES.map(({ icon: Icon, title, points }) => (
            <div key={title}>
              <Icon className="size-5 opacity-80" aria-hidden="true" />
              <h3 className="mt-4 font-medium">{title}</h3>
              <ul className="mt-4 grid gap-3 text-sm">
                {points.map((point) => (
                  <li key={point} className="flex gap-2.5">
                    <Check className="mt-0.5 size-4 shrink-0 opacity-70" aria-hidden="true" />
                    <span className="opacity-85">{point}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Faq() {
  return (
    <section id="preguntas" aria-labelledby="titulo-preguntas" className="scroll-mt-16 border-t">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-20 sm:px-6 lg:grid-cols-[1fr_1.6fr]">
        <SectionHeading
          id="titulo-preguntas"
          eyebrow="Preguntas frecuentes"
          title="Lo que conviene saber"
        />
        <Accordion type="single" collapsible className="w-full">
          {FAQ.map((item) => (
            <AccordionItem key={item.q} value={item.q}>
              <AccordionTrigger className="text-left text-base">{item.q}</AccordionTrigger>
              <AccordionContent className="text-muted-foreground">{item.a}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section aria-labelledby="titulo-cta" className="border-t bg-muted/40">
      <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-4 py-16 sm:px-6 md:flex-row md:items-center">
        <div>
          <h2 id="titulo-cta" className="text-2xl font-semibold tracking-tight">
            Empieza a organizar tus facturas
          </h2>
          <p className="mt-2 text-muted-foreground">Gratis y sin tarjeta.</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button asChild size="lg">
            <Link href="/registro">Crear cuenta</Link>
          </Button>
          <DemoButton size="lg" variant="outline" />
        </div>
      </div>
    </section>
  );
}
