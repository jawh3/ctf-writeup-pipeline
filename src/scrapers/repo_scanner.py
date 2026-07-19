
import os
import shutil
import subprocess
import hashlib
from pathlib import Path
from typing import List, Dict, Optional
from urllib.parse import urlparse

class RepoScanner:
    """
    Scans remote repositories (GitHub) for CTF artifacts.
    Clones repos, filters files, and organizes them into the artifacts directory.
    """
    
    # Files we definitely want
    INTERESTING_EXTENSIONS = {
        '.c', '.cpp', '.h', '.hpp',       # C/C++
        '.py', '.rb', '.pl', '.go',       # Scripts
        '.js', '.ts', '.php', '.html',    # Web
        '.java', '.jar',                  # Java
        '.rs',                            # Rust
        '.asm', '.s',                     # Assembly
        '.zip', '.tar', '.gz', '.7z', '.rar', # Archives
        '.pcap', '.pcapng',               # Network
        '.ko', '.sys',                    # Kernel modules
        '.dockerfile', 'dockerfile',      # Infra
        '.yml', '.yaml',                  # Config
        '.json',                          # Config
        '.elf', '.bin', '.exe', '.dll', '.so' # Binaries
    }
    
    # Files we generally ignore
    IGNORED_EXTENSIONS = {
        '.md', '.txt', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.git'
    }
    
    def __init__(self, artifacts_root: str = "data/artifacts"):
        self.artifacts_root = Path(os.getcwd()) / artifacts_root
        self.artifacts_root.mkdir(parents=True, exist_ok=True)
        self.temp_dir = self.artifacts_root / "temp_clone"
        
    def _clean_temp(self):
        """Clean up temporary clone directory."""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _is_interesting(self, file_path: Path) -> bool:
        """Heuristic to decide if a file is an artifact."""
        # 1. Check extension
        if file_path.suffix.lower() in self.INTERESTING_EXTENSIONS:
            return True
            
        # 2. Check strict filename
        if file_path.name.lower() in ['dockerfile', 'makefile', 'cmakelists.txt']:
            return True
            
        # 3. Check for binary (no extension, executable)
        # (Simplified check: if no extension and not hidden)
        if not file_path.suffix and not file_path.name.startswith('.'):
            return True
            
        return False

    def _parse_github_url(self, url: str) -> tuple[Optional[str], Optional[str]]:
        """
        Parses a GitHub URL into (repo_base_url, subpath).
        Example: https://github.com/user/repo/tree/main/challenges/pwn1
        Result: (https://github.com/user/repo, challenges/pwn1)
        """
        if "github.com" not in url:
            return None, None
            
        parsed = urlparse(url)
        path_parts = parsed.path.strip('/').split('/')
        
        if len(path_parts) < 2:
            return None, None
            
        user = path_parts[0]
        repo = path_parts[1]
        repo_base = f"https://github.com/{user}/{repo}"
        
        subpath = None
        # GitHub URLs usually have /tree/branch/subpath or /blob/branch/subpath
        if len(path_parts) > 4 and path_parts[2] in ['tree', 'blob']:
            subpath = "/".join(path_parts[4:])
            
        return repo_base, subpath

    def scan_repository(self, repo_url: str, event_slug: str, challenge_slug: str) -> List[Dict]:
        """
        Clones a repo and extracts artifacts for a specific challenge.
        Uses path-awareness to target the correct subfolders.
        """
        repo_base, target_subpath = self._parse_github_url(repo_url)
        
        if not repo_base:
            print(f"  [SKIP] Not a valid GitHub URL: {repo_url}")
            return []

        self._clean_temp()
        self.temp_dir.mkdir()
        
        found_artifacts = []
        target_dir = self.artifacts_root / event_slug / challenge_slug
        target_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"  [SCAN] Repository: {repo_base}")
        if target_subpath:
            print(f"  [SCAN] Targeting Subpath: {target_subpath}")
        
        try:
            # 1. Clone (Shallow)
            # Use GIT_TERMINAL_PROMPT=0 to prevent hanging on private repos
            env = os.environ.copy()
            env["GIT_TERMINAL_PROMPT"] = "0"
            
            subprocess.run(
                ["git", "clone", "--depth", "1", repo_base, str(self.temp_dir)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env
            )
            
            # 2. Walk and Filter
            # If we have a subpath, we start the walk there. Otherwise root.
            start_node = self.temp_dir
            if target_subpath:
                potential_start = self.temp_dir / target_subpath
                if potential_start.exists():
                    start_node = potential_start
                else:
                    print(f"  [WARN] Subpath {target_subpath} not found in repo, scanning root.")
            
            file_count = 0
            for root, dirs, files in os.walk(start_node):
                if '.git' in dirs: dirs.remove('.git') 
                
                for file in files:
                    file_path = Path(root) / file
                    
                    if self._is_interesting(file_path):
                        # Calculate relative path for cleanliness
                        rel_path = file_path.relative_to(start_node)
                        
                        # Dest path (flattens structure but keeps unique names if possible)
                        dest_filename = "_".join(rel_path.parts)
                        dest_path = target_dir / dest_filename
                        
                        # Copy
                        shutil.copy2(file_path, dest_path)
                        
                        # Hash
                        with open(dest_path, 'rb') as f:
                            file_hash = hashlib.sha256(f.read()).hexdigest()
                            
                        found_artifacts.append({
                            "filename": dest_filename,
                            "original_rel_path": str(rel_path),
                            "path": str(dest_path.relative_to(os.getcwd())),
                            "type": "file",
                            "hash": f"sha256:{file_hash}"
                        })
                        
                        file_count += 1
                        if file_count > 50: 
                            break
                if file_count > 50: break

        except subprocess.CalledProcessError:
            print("  [FAIL] Git clone failed.")
        except Exception as e:
            print(f"  [FAIL] Error scanning: {e}")
        finally:
            self._clean_temp()
            
        return found_artifacts
