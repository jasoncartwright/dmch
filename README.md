Generated page: https://jasoncartwright.github.io/dmch/

# Daily Mail Comment Headlines (dmch)

A Python script that fetches the Daily Mail homepage and replaces article headlines with their top-rated comments, creating a humorous alternative view of the news.

## What it does

1. Fetches the Daily Mail homepage
2. Extracts all article headlines
3. For each article, fetches the top-rated comment
4. Replaces the headline text with the top comment
5. **Preserves all images** - Links containing images are kept intact to maintain the visual layout
6. Removes the Daily Mail's scripts and iframes, which would otherwise rewrite the page, and points its links at the Daily Mail
7. Outputs the modified page as `index.html`, or fails without writing it if too few headlines (under 25%) were replaced

## Important Notes

- **Image Preservation**: The script automatically preserves all article links that contain images (e.g., thumbnail images, article photos). Only text-only headline links are replaced with comments. This ensures the visual layout of the page remains intact.
- **Validation**: Run `python validate_images.py` to verify that images are being preserved correctly in the generated output.

## Usage

### Local Usage

```bash
pip install -r requirements.txt
python dmch.py
```

This will generate an `index.html` file in the current directory.

### Automated Updates with GitHub Actions

The repository includes a GitHub Actions workflow that:
- Runs every hour automatically
- Executes `dmch.py` to generate a fresh `index.html`
- Deploys the page to GitHub Pages, without committing it to the repository
- Keeps its own schedule enabled, as GitHub disables schedules after 60 days without repository activity
- Can be triggered manually from the Actions tab

### GitHub Pages

The workflow deploys the page itself, so Pages needs to be set to use it:

1. Go to your repository Settings
2. Navigate to Pages
3. Under "Source", select "GitHub Actions"
4. Run the workflow from the Actions tab

If a run fails, the last deployed page stays up. Running the workflow on a branch other than `main` tests the build without deploying it.

Your page will be available at `https://[username].github.io/dmch/`

## Requirements

- Python 3.11+
- beautifulsoup4

## Credits

Inspired by the original Django/Google App Engine implementation at [jasoncartwright/dmcommentheadlines](https://github.com/jasoncartwright/dmcommentheadlines)
