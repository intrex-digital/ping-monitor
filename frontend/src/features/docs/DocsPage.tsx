import { useMemo, useState } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button } from '@/components'
import {
  BN_SECTIONS,
  DOC_VERSION,
  EN_SECTIONS,
  type DocBlock,
  type DocLanguage,
  type DocSection,
} from '@/features/docs/content'

const LANGUAGE_LABEL: Record<DocLanguage, string> = { en: 'English', bn: 'বাংলা' }

function Table({ block }: { block: Extract<DocBlock, { kind: 'table' }> }) {
  return (
    <div className="overflow-x-auto rounded-control border border-border">
      <table className="w-full min-w-[560px] border-collapse text-label">
        <thead className="bg-grid-header text-grid-header-text">
          <tr>
            {block.table.headers.map((header) => (
              <th
                key={header}
                className="border-r border-white/25 px-3 py-2 text-left last:border-r-0"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.table.rows.map((row, index) => (
            <tr key={index} className="border-t border-grid-border even:bg-grid-stripe">
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="px-3 py-2 align-top">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Block({ block }: { block: DocBlock }) {
  switch (block.kind) {
    case 'heading':
      return <h3 className="mt-5 text-section-title text-ink first:mt-0">{block.text}</h3>
    case 'paragraph':
      return <p className="mt-2 text-body leading-7 text-ink">{block.text}</p>
    case 'bullets':
      return (
        <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-5 text-body leading-7 text-ink">
          {block.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )
    case 'note':
      return (
        <div className="mt-4 rounded-control border border-status-warning/40 bg-status-warning/10 p-3 text-body leading-7 text-ink">
          {block.text}
        </div>
      )
    case 'table':
      return (
        <div className="mt-3">
          <Table block={block} />
        </div>
      )
    case 'image':
      return (
        <figure className="mt-4 overflow-hidden rounded-card border border-border bg-surface">
          <img src={block.src} alt={block.alt} className="w-full object-cover" loading="lazy" />
          <figcaption className="border-t border-border px-3 py-2 text-label text-muted">
            {block.caption}
          </figcaption>
        </figure>
      )
  }
}

function SectionNav({
  sections,
  active,
  onSelect,
}: {
  sections: readonly DocSection[]
  active: string
  onSelect: (id: string) => void
}) {
  return (
    <nav aria-label="Documentation sections" className="flex flex-col gap-0.5">
      {sections.map((section) => (
        <button
          key={section.id}
          type="button"
          onClick={() => onSelect(section.id)}
          className={`rounded-control px-2.5 py-2 text-left text-label hover:bg-background ${
            active === section.id ? 'bg-background font-medium text-primary' : 'text-ink'
          }`}
        >
          {section.title}
        </button>
      ))}
    </nav>
  )
}

export function DocsPage() {
  const [language, setLanguage] = useState<DocLanguage>('en')
  const sections = useMemo(() => (language === 'en' ? EN_SECTIONS : BN_SECTIONS), [language])
  const [active, setActive] = useState(sections[0]?.id ?? 'overview')
  const activeSection = sections.find((section) => section.id === active) ?? sections[0]

  function chooseLanguage(next: DocLanguage) {
    setLanguage(next)
    setActive((language === 'en' ? BN_SECTIONS : EN_SECTIONS)[0]?.id ?? 'overview')
  }

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-page-title">Documentation &amp; Operations Manual</h1>
              <Badge tone="neutral">v{DOC_VERSION}</Badge>
            </div>
            <p className="mt-1 text-label text-muted">
              Technical reference and day-to-day operating guide. English and easy Bangla.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-control border border-border bg-surface p-0.5">
              {(['en', 'bn'] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => chooseLanguage(option)}
                  className={`rounded-[5px] px-3 py-1.5 text-label ${
                    language === option
                      ? 'bg-primary text-on-primary'
                      : 'text-ink hover:bg-background'
                  }`}
                  aria-pressed={language === option}
                >
                  {LANGUAGE_LABEL[option]}
                </button>
              ))}
            </div>
            <Button variant="secondary" onClick={() => window.print()}>
              Print / Save PDF
            </Button>
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
          <aside className="h-fit rounded-card border border-border bg-surface p-3 lg:sticky lg:top-4">
            <p className="mb-2 px-2.5 text-label font-medium text-muted">Contents</p>
            <SectionNav sections={sections} active={active} onSelect={setActive} />
            <div className="mt-3 border-t border-border px-2.5 pt-3 text-label text-muted">
              <p>Version {DOC_VERSION}</p>
              <p>Updated 13 December 2026</p>
            </div>
          </aside>

          <article className="min-w-0 rounded-card border border-border bg-surface p-4 sm:p-6">
            <div className="mb-4 border-b border-border pb-3">
              <p className="text-label text-muted">
                {language === 'en'
                  ? 'PulseMonitor technical documentation and user manual'
                  : 'PulseMonitor টেকনিক্যাল ডকুমেন্টেশন ও ইউজার ম্যানুয়াল'}
              </p>
            </div>
            {activeSection ? (
              <>
                <h2 className="text-page-title text-ink">{activeSection.title}</h2>
                <div className="mt-3">
                  {activeSection.blocks.map((block, index) => (
                    <Block key={index} block={block} />
                  ))}
                </div>
              </>
            ) : null}
          </article>
        </div>
      </div>
    </AppLayout>
  )
}
