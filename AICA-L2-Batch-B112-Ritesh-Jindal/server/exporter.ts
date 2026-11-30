import * as archiverModule from 'archiver';
import PDFDocument from 'pdfkit';
import fs from 'fs';
import path from 'path';
import { Response } from 'express';

// Helper to safely construct zip archive across module formats
function createZipArchive(options: any = { zlib: { level: 9 } }) {
  if (typeof archiverModule === 'function') {
    return (archiverModule as any)('zip', options);
  }
  if ((archiverModule as any).default && typeof (archiverModule as any).default === 'function') {
    return (archiverModule as any).default('zip', options);
  }
  if ((archiverModule as any).ZipArchive) {
    return new (archiverModule as any).ZipArchive(options);
  }
  throw new Error('Unsupported archiver format');
}

export interface ResumeRecord {
  id: string;
  job_id: string;
  candidate_name: string;
  source_type: string;
  file_name?: string;
  file_path?: string;
  file_type?: string;
  pasted_text?: string;
  extracted_text: string;
  match_score?: number | null;
  summary?: string;
  matching_skills?: string;
  missing_skills?: string;
  recommendation?: string;
  mandatory_eligibility?: string | null;
  location_status?: string | null;
  detected_city?: string | null;
  assessment_status?: string | null;
  is_provisional?: number;
  unconfirmed_points?: number;
  is_shortlisted: number;
  created_at: string;
  duplicate_warning?: string | null;
}

function formatScoreText(resume: ResumeRecord): string {
  if (resume.match_score === null || resume.match_score === undefined) {
    return 'Unscored';
  }
  const base = `${resume.match_score}/100`;
  if (resume.is_provisional && (resume.unconfirmed_points || 0) > 0) {
    return `${base} (Provisional, +${resume.unconfirmed_points} pts unconfirmed)`;
  }
  return base;
}

export function generatePdfBufferForResume(resume: ResumeRecord, jobTitle: string): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const doc = new PDFDocument({ margin: 40, size: 'A4' });
    const chunks: Buffer[] = [];

    doc.on('data', (chunk) => chunks.push(chunk));
    doc.on('end', () => resolve(Buffer.concat(chunks)));
    doc.on('error', (err) => reject(err));

    // Header styling
    doc.rect(0, 0, doc.page.width, 114).fill('#1e293b');

    doc.fillColor('#818cf8').fontSize(8.5).font('Helvetica-Bold');
    doc.text('OKOS TALENTIQ | CANDIDATE EVALUATION DOSSIER', 40, 16);

    doc.fillColor('#ffffff').fontSize(18).font('Helvetica-Bold');
    doc.text(resume.candidate_name, 40, 32);

    doc.fillColor('#94a3b8').fontSize(9.5).font('Helvetica');
    doc.text(`Position: ${jobTitle}`, 40, 56);
    doc.text(
      `Match Score: ${formatScoreText(resume)} | Shortlist: ${resume.is_shortlisted ? 'Shortlisted' : 'Not Shortlisted'}`,
      40,
      71
    );
    const metaLine = [
      resume.mandatory_eligibility ? `Mandatory Eligibility: ${resume.mandatory_eligibility}` : null,
      resume.detected_city ? `Detected City: ${resume.detected_city}` : resume.location_status ? `Location: ${resume.location_status}` : null,
      resume.assessment_status ? `Status: ${resume.assessment_status}` : null,
    ]
      .filter(Boolean)
      .join(' | ');
    if (metaLine) {
      doc.text(metaLine, 40, 86, { width: doc.page.width - 80 });
    }

    doc.moveDown(3);
    doc.y = 130;

    // Screening highlights box
    if (resume.summary) {
      doc.fillColor('#0f172a').fontSize(11).font('Helvetica-Bold');
      doc.text('Screening Summary:');
      doc.moveDown(0.3);
      doc.fontSize(9.5).font('Helvetica').fillColor('#334155');
      doc.text(resume.summary, { width: doc.page.width - 80, lineGap: 2 });
      doc.moveDown(0.8);
    }

    // Matching & Gaps
    let matchingArr: string[] = [];
    let missingArr: string[] = [];
    try {
      if (resume.matching_skills) matchingArr = JSON.parse(resume.matching_skills);
      if (resume.missing_skills) missingArr = JSON.parse(resume.missing_skills);
    } catch {
      // ignore
    }

    if (matchingArr.length > 0) {
      doc.fontSize(10).font('Helvetica-Bold').fillColor('#166534');
      doc.text('Matched Criteria: ', { continued: true });
      doc.font('Helvetica').fillColor('#15803d').text(matchingArr.join(', '));
      doc.moveDown(0.4);
    }

    if (missingArr.length > 0) {
      doc.fontSize(10).font('Helvetica-Bold').fillColor('#991b1b');
      doc.text('Gaps / Unverified: ', { continued: true });
      doc.font('Helvetica').fillColor('#b91c1c').text(missingArr.join(', '));
      doc.moveDown(0.6);
    }

    doc.fontSize(8.5).font('Helvetica-Oblique').fillColor('#64748b');
    doc.text(
      'Note: Resume statements represent candidate-reported evidence, not independent credential verification. Shortlist and hiring decisions remain with the recruiter.'
    );
    doc.moveDown(0.8);

    // Divider
    doc.strokeColor('#cbd5e1').lineWidth(1).moveTo(40, doc.y).lineTo(doc.page.width - 40, doc.y).stroke();
    doc.moveDown(1);

    // Resume Body
    doc.fontSize(12).font('Helvetica-Bold').fillColor('#1e293b').text('Submitted Resume Content:');
    doc.moveDown(0.5);
    doc.fontSize(9.5).font('Helvetica').fillColor('#1e293b');

    const content = resume.pasted_text || resume.extracted_text || 'No resume content recorded.';
    doc.text(content, {
      align: 'left',
      lineGap: 3,
    });

    // App Footer
    doc.fontSize(8).fillColor('#94a3b8').font('Helvetica');
    doc.text(
      'Generated via Okos TalentIQ — Explainable Resume Screening Platform',
      40,
      doc.page.height - 25,
      { align: 'center', width: doc.page.width - 80 }
    );

    doc.end();
  });
}

function escapeCsvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '';
  const str = String(value).replace(/"/g, '""');
  return `"${str}"`;
}

export async function bundleShortlistedResumesToZip(
  resumes: ResumeRecord[],
  jobTitle: string,
  res: Response
): Promise<void> {
  const archive = createZipArchive({ zlib: { level: 9 } });

  const safeJobTitle = jobTitle.replace(/[^a-zA-Z0-9_\-]/g, '_');
  const filename = `Okos_TalentIQ_${safeJobTitle}_Shortlisted_CVs.zip`;

  res.setHeader('Content-Type', 'application/zip');
  res.setHeader('Content-Disposition', `attachment; filename="${filename}"`);

  archive.pipe(res);

  // Summary CSV data
  let csvContent =
    'Candidate Name,Match Score,Provisional,Mandatory Eligibility,Location Match,Detected City,Assessment Status,Recommendation,Shortlisted,Source,Matched Criteria,Gaps,Summary\n';

  for (let i = 0; i < resumes.length; i++) {
    const resume = resumes[i];
    const safeName = (resume.candidate_name || `Candidate_${i + 1}`)
      .replace(/[^a-zA-Z0-9_\-\s]/g, '')
      .trim();

    let matchingSkills = '';
    let missingSkills = '';
    try {
      if (resume.matching_skills) matchingSkills = JSON.parse(resume.matching_skills).join('; ');
      if (resume.missing_skills) missingSkills = JSON.parse(resume.missing_skills).join('; ');
    } catch {
      // ignore
    }

    const scoreCell =
      resume.match_score !== null && resume.match_score !== undefined ? String(resume.match_score) : 'Unscored';
    const provisionalCell =
      resume.is_provisional && (resume.unconfirmed_points || 0) > 0
        ? `Yes (+${resume.unconfirmed_points} unconfirmed)`
        : 'No';

    csvContent += [
      escapeCsvCell(safeName),
      escapeCsvCell(scoreCell),
      escapeCsvCell(provisionalCell),
      escapeCsvCell(resume.mandatory_eligibility || ''),
      escapeCsvCell(resume.location_status || ''),
      escapeCsvCell(resume.detected_city || ''),
      escapeCsvCell(resume.assessment_status || ''),
      escapeCsvCell(resume.recommendation || ''),
      escapeCsvCell(resume.is_shortlisted ? 'Yes' : 'No'),
      escapeCsvCell(resume.source_type),
      escapeCsvCell(matchingSkills),
      escapeCsvCell(missingSkills),
      escapeCsvCell(resume.summary || ''),
    ].join(',') + '\n';

    // Handle CV file
    if (resume.source_type === 'file' && resume.file_path && fs.existsSync(resume.file_path)) {
      const originalExt = path.extname(resume.file_name || resume.file_path);
      const zipEntryName = `${String(i + 1).padStart(2, '0')}_${safeName}${originalExt}`;
      archive.file(resume.file_path, { name: zipEntryName });
    } else {
      try {
        const pdfBuffer = await generatePdfBufferForResume(resume, jobTitle);
        const zipEntryName = `${String(i + 1).padStart(2, '0')}_${safeName}_CV.pdf`;
        archive.append(pdfBuffer, { name: zipEntryName });
      } catch (err) {
        console.error('Error generating PDF for candidate', safeName, err);
        archive.append(resume.pasted_text || resume.extracted_text, {
          name: `${String(i + 1).padStart(2, '0')}_${safeName}_Resume.txt`,
        });
      }
    }
  }

  archive.append(csvContent, { name: '00_Okos_TalentIQ_Candidate_Summary.csv' });

  await archive.finalize();
}
