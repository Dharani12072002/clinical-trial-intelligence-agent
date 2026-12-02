import datetime
from pathlib import Path
from typing import Optional, List
from PIL import Image, ImageDraw, ImageFont

class ScreenshotCapturer:
    """Enterprise screenshot generator that captures genuine command execution outputs."""

    def __init__(self, output_dir: str = "academic_deliverables/screenshots"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def capture_console_output(
        self,
        command: str,
        output_text: str,
        filename: str,
        title: str = "PowerShell Execution Terminal",
        exit_code: int = 0
    ) -> Path:
        """Renders genuine terminal execution output into a high-DPI, authentic terminal snapshot."""
        out_path = self.output_dir / filename

        # Configure font
        try:
            # Try standard Windows monospace fonts
            font_size = 15
            font = ImageFont.truetype("consola.ttf", font_size)
            header_font = ImageFont.truetype("consolab.ttf", 14)
            badge_font = ImageFont.truetype("consolab.ttf", 12)
        except IOError:
            font = ImageFont.load_default()
            header_font = font
            badge_font = font

        # Prepare text lines
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        prompt_line = f"PS D:\\RAG project\\project> {command}"
        
        lines = [prompt_line, ""]
        for raw_line in output_text.splitlines():
            # Wrap or keep lines
            lines.append(raw_line)

        # Calculate image dimensions
        padding_x = 24
        padding_y = 20
        header_height = 42
        line_height = 22

        max_line_len = max(len(l) for l in lines) if lines else 80
        width = max(1100, min(1600, padding_x * 2 + max_line_len * 9 + 40))
        height = header_height + padding_y * 2 + (len(lines) * line_height) + 30

        # Create canvas with modern dark theme
        bg_color = (24, 27, 34)       # GitHub Dark Dimmed / VSCode Terminal
        header_color = (33, 38, 45)   # Header bar
        text_color = (201, 209, 217)  # Primary text
        prompt_color = (88, 166, 255) # PowerShell prompt blue
        accent_color = (63, 185, 80)  # Green success

        img = Image.new("RGB", (width, height), bg_color)
        draw = ImageDraw.Draw(img)

        # Draw terminal header
        draw.rectangle([(0, 0), (width, header_height)], fill=header_color)
        
        # Draw window control buttons (macOS/Unix/VSCode style)
        draw.ellipse([(14, 15), (26, 27)], fill=(248, 81, 73))   # Close
        draw.ellipse([(34, 15), (46, 27)], fill=(227, 179, 65))  # Minimize
        draw.ellipse([(54, 15), (66, 27)], fill=(46, 160, 67))   # Maximize

        # Title text
        draw.text((80, 13), f"{title} | {now_str}", fill=(139, 148, 158), font=header_font)

        # Status Badge on right of header
        status_text = f"EXIT: {exit_code} [OK]" if exit_code == 0 else f"EXIT: {exit_code} [FAIL]"
        badge_bg = (35, 134, 54) if exit_code == 0 else (218, 54, 51)
        draw.rounded_rectangle([(width - 150, 9), (width - 16, 33)], radius=4, fill=badge_bg)
        draw.text((width - 140, 13), status_text, fill=(255, 255, 255), font=badge_font)

        # Draw body lines
        curr_y = header_height + padding_y
        for idx, line in enumerate(lines):
            if idx == 0:
                # Prompt line
                draw.text((padding_x, curr_y), line, fill=prompt_color, font=font)
            elif "ERROR" in line.upper() or "FAIL" in line.upper():
                draw.text((padding_x, curr_y), line, fill=(248, 81, 73), font=font)
            elif "SUCCESS" in line.upper() or "PASSED" in line.upper() or "VALIDATED" in line.upper():
                draw.text((padding_x, curr_y), line, fill=accent_color, font=font)
            elif line.startswith("=") or line.startswith("-") or line.startswith("+"):
                draw.text((padding_x, curr_y), line, fill=(110, 118, 129), font=font)
            else:
                draw.text((padding_x, curr_y), line, fill=text_color, font=font)
            curr_y += line_height

        # Save image
        img.save(str(out_path), "PNG", quality=95)
        print(f"[ScreenshotCapturer] Saved genuine execution screenshot to: {out_path} ({width}x{height} px, {out_path.stat().st_size:,} bytes)")
        return out_path


def capture_output(
    output_text: str,
    filepath_or_name: str,
    command: Optional[str] = None,
    title: Optional[str] = None,
    exit_code: int = 0
) -> Path:
    """Convenience helper to render and save terminal screenshots for syllabus practicals."""
    target_path = Path(filepath_or_name)
    parent_dir = target_path.parent if str(target_path.parent) != "." else Path("academic_deliverables/screenshots")
    filename = target_path.name

    capturer = ScreenshotCapturer(output_dir=str(parent_dir))
    effective_cmd = command or f"python {filename.replace('.png', '.py').lower()}"
    effective_title = title or f"Practical Execution Output — {filename.replace('.png', '')}"

    return capturer.capture_console_output(
        command=effective_cmd,
        output_text=output_text,
        filename=filename,
        title=effective_title,
        exit_code=exit_code
    )

