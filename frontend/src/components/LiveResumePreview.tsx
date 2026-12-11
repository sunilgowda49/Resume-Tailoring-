"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { LayoutBudget, ResumeSchema } from "@/types/tailorcv";

interface LiveResumePreviewProps {
  resume: ResumeSchema | null;
  layoutBudget: LayoutBudget | null;
  onDownloadPDF: () => Promise<void>;
  onDownloadDOCX: () => Promise<void>;
  exportingFormat: "pdf" | "docx" | null;
}

// US Letter at 96 DPI: 8.5in = 816px, 11in = 1056px
const PAGE_WIDTH_PX = 816;
const PAGE_HEIGHT_PX = 1056;

function sanitizeAscii(text: string): string {
  if (!text) return "";
  return text
    .replace(/[\u2010-\u2015\u2212\ufe63\uff0d]/g, "-")
    .replace(/[\u2018-\u201b\u2032]/g, "'")
    .replace(/[\u201c-\u201f\u2033]/g, '"')
    .replace(/\u2026/g, "...")
    .replace(/[\u00a0\u2000-\u200a\u202f\u205f\u3000]/g, " ")
    .replace(/[\u200b-\u200d\ufeff\u00ad]/g, "")
    .replace(/[\u2192\u2794\u27a1]/g, "->")
    .replace(/[\u2022\u25aa\u25ab\u25cf\u25cb\u25a0\u25a1\u2713\u2714\u2756\u27a2]/g, "-")
    .normalize("NFKD")
    .replace(/[^\x20-\x7E]/g, "")
    .replace(/[ \t]+/g, " ")
    .trim();
}

export function LiveResumePreview({
  resume,
  layoutBudget,
  onDownloadPDF,
  onDownloadDOCX,
  exportingFormat,
}: LiveResumePreviewProps) {
  const [zoom, setZoom] = useState<number>(0.68);
  const paperRef = useRef<HTMLDivElement | null>(null);
  const [measuredOverflow, setMeasuredOverflow] = useState(false);

  useEffect(() => {
    const el = paperRef.current;
    if (!el || !resume) {
      setMeasuredOverflow(false);
      return;
    }
    const check = () => {
      // Allow slight 6px tolerance for subpixel rounding
      setMeasuredOverflow(el.scrollHeight > PAGE_HEIGHT_PX + 6);
    };
    check();
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, [resume]);

  const isOverflow =
    measuredOverflow || (layoutBudget ? !layoutBudget.fits_one_page : false);

  const contactLine = resume
    ? [
        resume.contact.email,
        resume.contact.phone,
        resume.contact.location,
        resume.contact.linkedin,
        resume.contact.github,
        resume.contact.portfolio,
        ...resume.contact.other_links,
      ]
        .map((v) => sanitizeAscii(v || ""))
        .filter(Boolean)
    : [];

  return (
    <section className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-slate-100/70 shadow-sm">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-3.5 py-2.5">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-slate-600" />
          <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
            1-Page ATS Preview
          </span>

          {resume && (
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                isOverflow
                  ? "border-amber-300 bg-amber-50 text-amber-800"
                  : "border-emerald-200 bg-emerald-50 text-emerald-700"
              }`}
            >
              {isOverflow ? (
                <>
                  <AlertTriangle className="h-3 w-3" />
                  Page Overflow Warning
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-3 w-3" />
                  Fits 1 Page
                  {layoutBudget ? ` (${layoutBudget.estimated_lines}/${layoutBudget.max_one_page_lines} ln)` : ""}
                </>
              )}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {/* Zoom Controls */}
          <div className="hidden items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5 sm:flex">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.48, +(z - 0.08).toFixed(2)))}
              title="Zoom out"
              className="rounded p-1 text-slate-600 hover:bg-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-1.5 font-mono text-[10px] font-medium text-slate-700 tabular-nums">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(1.0, +(z + 0.08).toFixed(2)))}
              title="Zoom in"
              className="rounded p-1 text-slate-600 hover:bg-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
          </div>

          <button
            type="button"
            onClick={() => void onDownloadDOCX()}
            disabled={!resume || exportingFormat !== null}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-45"
          >
            {exportingFormat === "docx" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            <span>DOCX</span>
          </button>

          <button
            type="button"
            onClick={() => void onDownloadPDF()}
            disabled={!resume || exportingFormat !== null}
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-45"
          >
            {exportingFormat === "pdf" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            <span>PDF</span>
          </button>
        </div>
      </div>

      {/* Overflow Warning Banner */}
      {isOverflow && resume && (
        <div className="flex items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-3.5 py-2 text-[11px] text-amber-900">
          <div className="flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>
              Content exceeds 1 US Letter page. Shorten bullets with inline Edit or trim entries in Master Profile for crisp 1-page ATS compliance.
            </span>
          </div>
        </div>
      )}

      {/* Paper Viewport */}
      <div className="studio-scroll flex-1 overflow-auto p-4">
        {!resume ? (
          <div className="flex h-full min-h-[320px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white/60 p-6 text-center">
            <FileText className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-xs font-semibold text-slate-700">
              Live ATS Resume Sheet
            </p>
            <p className="mt-1 max-w-xs text-[11px] text-slate-500">
              Your print-accurate US Letter 1-page resume appears here as soon as a resume is loaded or tailored.
            </p>
          </div>
        ) : (
          <div
            className="mx-auto origin-top transition-transform duration-150"
            style={{
              width: `${PAGE_WIDTH_PX * zoom}px`,
              minHeight: `${PAGE_HEIGHT_PX * zoom}px`,
            }}
          >
            <div
              ref={paperRef}
              className="ats-paper relative origin-top-left bg-white shadow-paper"
              style={{
                width: `${PAGE_WIDTH_PX}px`,
                minHeight: `${PAGE_HEIGHT_PX}px`,
                padding: "38px 44px",
                fontFamily: 'Arial, Calibri, "Inter", sans-serif',
                transform: `scale(${zoom})`,
                transformOrigin: "top left",
              }}
            >
              {/* Visual 1-page bottom boundary guide when overflowing */}
              {measuredOverflow && (
                <div
                  className="pointer-events-none absolute left-0 right-0 border-t-2 border-dashed border-amber-500"
                  style={{ top: `${PAGE_HEIGHT_PX}px` }}
                >
                  <span className="ml-4 -mt-5 inline-block rounded bg-amber-500 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-white">
                    Page 1 Boundary (PDF Export Auto-Fits 1 Page)
                  </span>
                </div>
              )}

              {/* Header */}
              <header className="text-center">
                <h1 className="text-[21px] font-bold tracking-tight text-slate-900">
                  {sanitizeAscii(resume.contact.full_name) || "Candidate Resume"}
                </h1>
                {contactLine.length > 0 && (
                  <p className="mt-0.5 text-[11.5px] text-slate-600">
                    {contactLine.join(" | ")}
                  </p>
                )}
              </header>

              {/* Summary */}
              {resume.summary.trim() && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Professional Summary
                  </h2>
                  <p className="mt-1 text-[13px] leading-[1.3] text-slate-800">
                    {sanitizeAscii(resume.summary)}
                  </p>
                </section>
              )}

              {/* Technical Skills */}
              {resume.skills.some((s) => s.items.length > 0) && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Technical Skills
                  </h2>
                  <div className="mt-1 space-y-0.5 text-[12.8px] leading-[1.28]">
                    {resume.skills
                      .filter((cat) => cat.items.length > 0)
                      .map((cat, idx) => (
                        <div key={`${cat.category}-${idx}`}>
                          <span className="font-bold text-slate-900">
                            {sanitizeAscii(cat.category) || "Skills"}:{" "}
                          </span>
                          <span className="text-slate-800">
                            {cat.items.map((item) => sanitizeAscii(item)).filter(Boolean).join(", ")}
                          </span>
                        </div>
                      ))}
                  </div>
                </section>
              )}

              {/* Experience */}
              {resume.experience.length > 0 && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Experience
                  </h2>
                  <div className="mt-1 space-y-2">
                    {resume.experience.map((exp) => {
                      const title = [sanitizeAscii(exp.role), sanitizeAscii(exp.company)]
                        .filter(Boolean)
                        .join(" - ");
                      const dates = [sanitizeAscii(exp.start_date), sanitizeAscii(exp.end_date)]
                        .filter(Boolean)
                        .join(" - ");
                      const meta = [sanitizeAscii(exp.location), dates]
                        .filter(Boolean)
                        .join(" | ");
                      return (
                        <div key={exp.id}>
                          <div className="flex items-baseline justify-between gap-3">
                            <span className="text-[13.2px] font-bold text-slate-900">
                              {title}
                            </span>
                            <span className="shrink-0 text-[11.5px] text-slate-600">
                              {meta}
                            </span>
                          </div>
                          {exp.bullets.length > 0 && (
                            <ul className="mt-0.5 list-disc space-y-0.5 pl-4 text-[12.8px] leading-[1.28] text-slate-800">
                              {exp.bullets.map((b, bIdx) => (
                                <li key={bIdx}>{sanitizeAscii(b)}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Projects */}
              {resume.projects.length > 0 && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Projects
                  </h2>
                  <div className="mt-1 space-y-1.5">
                    {resume.projects.map((proj) => {
                      const stack =
                        proj.tech_stack.length > 0
                          ? proj.tech_stack.map((t) => sanitizeAscii(t)).filter(Boolean).join(", ")
                          : sanitizeAscii(proj.role_or_tech);
                      const dates = [sanitizeAscii(proj.start_date), sanitizeAscii(proj.end_date)]
                        .filter(Boolean)
                        .join(" - ");
                      return (
                        <div key={proj.id}>
                          <div className="flex items-baseline justify-between gap-3">
                            <span className="text-[13.2px] font-bold text-slate-900">
                              {sanitizeAscii(proj.name)}
                              {stack ? (
                                <span className="font-normal italic text-slate-700">
                                  {" "}
                                  | {stack}
                                </span>
                              ) : null}
                            </span>
                            <span className="shrink-0 text-[11.5px] text-slate-600">
                              {dates}
                            </span>
                          </div>
                          {proj.bullets.length > 0 && (
                            <ul className="mt-0.5 list-disc space-y-0.5 pl-4 text-[12.8px] leading-[1.28] text-slate-800">
                              {proj.bullets.map((b, bIdx) => (
                                <li key={bIdx}>{sanitizeAscii(b)}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Education */}
              {resume.education.length > 0 && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Education
                  </h2>
                  <div className="mt-1 space-y-0.5">
                    {resume.education.map((edu) => {
                      const degreeStr = [sanitizeAscii(edu.degree), sanitizeAscii(edu.field_of_study)]
                        .filter(Boolean)
                        .join(" in ");
                      const title = [degreeStr, sanitizeAscii(edu.institution)]
                        .filter(Boolean)
                        .join(" - ");
                      const right = [
                        sanitizeAscii(edu.graduation_date),
                        edu.gpa ? `GPA: ${sanitizeAscii(edu.gpa)}` : "",
                      ]
                        .filter(Boolean)
                        .join(" | ");
                      return (
                        <div
                          key={edu.id}
                          className="flex items-baseline justify-between gap-3 text-[12.8px]"
                        >
                          <span className="font-bold text-slate-900">
                            {title}
                          </span>
                          <span className="shrink-0 text-[11.5px] text-slate-600">
                            {right}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Certifications */}
              {resume.certifications.length > 0 && (
                <section className="mt-2.5">
                  <h2 className="border-b border-slate-700 pb-0.5 text-[14.5px] font-bold uppercase tracking-wide text-slate-900">
                    Certifications
                  </h2>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[12.8px] text-slate-800">
                    {resume.certifications.map((cert) => (
                      <li key={cert.id}>
                        {[sanitizeAscii(cert.name), sanitizeAscii(cert.issuer), sanitizeAscii(cert.date)]
                          .filter(Boolean)
                          .join(" - ")}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
