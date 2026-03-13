import os
from docx import Document
from fpdf import FPDF
from datetime import datetime

class Exporter:
    def __init__(self, output_dir="exports"):
        self.output_dir = output_dir
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    def _get_filename(self, session_title: str, ext: str) -> str:
        clean_title = "".join([c if c.isalnum() else "_" for c in session_title])
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{clean_title}_{timestamp}.{ext}"
        return os.path.join(self.output_dir, filename)

    def export_markdown(self, title: str, summary: str, transcript: list) -> str:
        filepath = self._get_filename(title, "md")
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"# MinutesMaster Session: {title}\n\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write("---\n\n")
            if summary:
                f.write(summary)
            else:
                f.write("No summary available.\n")
                
            f.write("\n\n---\n\n## Full Transcript\n\n")
            for line in transcript:
                f.write(f"**[{line['timestamp']}] {line['speaker']}**: {line['text']}\n\n")
                
        return filepath

    def export_docx(self, title: str, summary: str, transcript: list) -> str:
        filepath = self._get_filename(title, "docx")
        doc = Document()
        
        doc.add_heading(f"MinutesMaster Session: {title}", 0)
        doc.add_paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        if summary:
            # Simple parsing of markdown headings in summary
            for paragraph in summary.split("\n\n"):
                if paragraph.startswith("## "):
                    doc.add_heading(paragraph[3:], level=2)
                elif paragraph.startswith("### "):
                    doc.add_heading(paragraph[4:], level=3)
                elif paragraph.strip():
                    doc.add_paragraph(paragraph.strip())
        
        doc.add_page_break()
        doc.add_heading("Full Transcript", level=1)
        
        for line in transcript:
            p = doc.add_paragraph()
            p.add_run(f"[{line['timestamp']}] {line['speaker']}: ").bold = True
            p.add_run(line['text'])
            
        doc.save(filepath)
        return filepath

    def export_pdf(self, title: str, summary: str, transcript: list) -> str:
        filepath = self._get_filename(title, "pdf")
        
        class PDF(FPDF):
            def header(self):
                self.set_font('Helvetica', 'B', 15)
                self.cell(0, 10, 'MinutesMaster AI Notes', 0, 1, 'C')
                self.ln(5)

            def footer(self):
                self.set_y(-15)
                self.set_font('Helvetica', 'I', 8)
                self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

        pdf = PDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 10, title)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 10, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", 0, 1)
        pdf.ln(5)

        pdf.set_font("Helvetica", "", 11)
        if summary:
            # Render very basic text (FPDF needs HTMLMixin for true markdown, so we keep it plain for now)
            pdf.multi_cell(0, 6, text=summary.replace("## ", "\n\n").replace("### ", "\n"))
            
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 10, "Full Transcript", 0, 1)
        pdf.ln(5)
        
        pdf.set_font("Helvetica", "", 10)
        for line in transcript:
            bold_prefix = f"[{line['timestamp']}] {line['speaker']}:"
            # Since standard fpdf doesn't allow inline bold mixing easily without HTML, 
            # we write it as plain text to keep dependencies light.
            pdf.multi_cell(0, 6, f"{bold_prefix} {line['text']}")
            pdf.ln(2)
            
        pdf.output(filepath)
        return filepath
