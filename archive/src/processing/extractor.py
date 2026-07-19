import re
from typing import List, Dict, Any

class CodeExtractor:
    """Extracts code blocks, commands, and assets from markdown content."""
    
    def __init__(self):
        # Regex for markdown code blocks: ```lang ... ```
        # Captures the language (group 1) and the code content (group 2)
        self.code_block_pattern = re.compile(r'```(\w*)\s*\n(.*?)```', re.DOTALL)
        
        # Regex for potential flags (standard CTF formats)
        self.flag_pattern = re.compile(r'ctf\{[^}]+\}|flag\{[^}]+\}|knightctf\{[^}]+\}', re.IGNORECASE)
        
        # Common file extensions in CTF challenges
        self.asset_extensions = ['.zip', '.tar', '.gz', '.py', '.c', '.cpp', '.exe', '.bin', '.jpg', '.png', '.pcap', '.pdf']

    def extract_code_blocks(self, content: str) -> List[Dict[str, str]]:
        """Finds all markdown code blocks."""
        matches = self.code_block_pattern.findall(content)
        blocks = []
        for lang, code in matches:
            # Clean up language tag and whitespace
            lang = lang.strip().lower()
            code = code.strip()
            if code:
                blocks.append({
                    'language': lang if lang else 'text',
                    'content': code,
                    'type': 'code_block'
                })
        return blocks

    def extract_potential_assets(self, content: str) -> List[str]:
        """Finds links to interesting files."""
        # Simple heuristic: find URLs ending in specific extensions
        # Looks for http/https URLs that don't contain spaces/quotes
        urls = re.findall(r'https?://[^\s<>")]+', content)
        assets = []
        for url in urls:
            # Check if URL ends with an interesting extension
            # We strip punctuation just in case the regex caught a trailing dot or comma
            clean_url = url.rstrip('.,;)')
            if any(clean_url.lower().endswith(ext) for ext in self.asset_extensions):
                assets.append(clean_url)
        return list(set(assets)) # Deduplicate

    def extract_flags(self, content: str) -> List[str]:
        """Finds strings looking like flags (for filtering or labeling)."""
        return self.flag_pattern.findall(content)

    def process(self, content: str) -> Dict[str, Any]:
        """Run all extractions on a piece of text."""
        if not content:
            return {'code_blocks': [], 'assets': [], 'flags': []}
            
        return {
            'code_blocks': self.extract_code_blocks(content),
            'assets': self.extract_potential_assets(content),
            'flags': self.extract_flags(content)
        }
