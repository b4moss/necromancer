import json
import os
import subprocess
from pathlib import Path


_REQUIRED_KEYS = (
    "endpoint",
    "username",
    "password",
    "upload_folder",
    "delete_after_upload",
)


def load_opencloud_config(
    config_path: str = str(Path(__file__).resolve().parent.parent / "config" / "upload.json"),
):
    """
    Load OpenCloud configuration from upload.json.
    Expected structure:
    {
      "provider": "opencloud",
      "opencloud": {
        "endpoint": "https://host/dav/spaces/<space-id>/",
        "username": "...",
        "password": "...",  # OpenCloud app token
        "upload_folder": "Scans/",
        "delete_after_upload": true
      }
    }
    Returns the "opencloud" section as a flat dict.
    Raises ValueError if the section is missing/invalid or required keys are bad.
    """
    with open(config_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    opencloud_cfg = raw.get("opencloud")
    if not isinstance(opencloud_cfg, dict):
        raise ValueError("Invalid 'opencloud' section in upload.json")

    for key in _REQUIRED_KEYS:
        if key not in opencloud_cfg:
            raise ValueError(f"Missing '{key}' in opencloud section of upload.json")

    for key in ("endpoint", "username", "password", "upload_folder"):
        value = opencloud_cfg[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Invalid '{key}' in opencloud section of upload.json")

    if not isinstance(opencloud_cfg["delete_after_upload"], bool):
        raise ValueError("Invalid 'delete_after_upload' in opencloud section of upload.json")

    return opencloud_cfg


def test_opencloud_connection() -> bool:
    """
    Lightweight connectivity test to the configured OpenCloud WebDAV endpoint.
    Prefer PROPFIND with Depth: 0 (207 Multi-Status is success).
    """
    try:
        config = load_opencloud_config()

        endpoint = config.get("endpoint")
        if not endpoint:
            print("OpenCloud endpoint is not configured.")
            return False

        # Avoid -v: curl verbose mode prints Authorization headers into logs.
        # Use an argv list so space-id `$` is never shell-expanded.
        curl_cmd = [
            "curl", "-sS", "-i",
            "-X", "PROPFIND",
            "-H", "Depth: 0",
            "-u", f"{config['username']}:{config['password']}",
            "-k", endpoint,
        ]
        print(
            "Testing OpenCloud connectivity: "
            "curl -sS -i -X PROPFIND -H 'Depth: 0' -u 'USERNAME:PASSWORD' -k '<endpoint>'"
        )

        result = subprocess.run(curl_cmd, capture_output=True, text=True)

        print("\n===== OpenCloud connectivity check output =====")
        print("stdout:")
        print(result.stdout)
        print("\nstderr:")
        print(result.stderr)
        print("===== end of output =====\n")

        response_lines = result.stdout.strip().split("\n")
        status_line = next((line for line in response_lines if line.startswith("HTTP/")), None)

        if not status_line:
            print("Could not find HTTP status line for connectivity check")
            return False

        print(f"Connectivity response: {status_line}")
        parts = status_line.split()
        if len(parts) < 2:
            print(f"Invalid HTTP status line: {status_line}")
            return False

        try:
            status_code = int(parts[1])
        except ValueError:
            print(f"Failed to parse HTTP status code: {status_line}")
            return False

        # 2xx including 207 Multi-Status are OK for PROPFIND.
        if 200 <= status_code < 300:
            print(f"OpenCloud connectivity OK (status={status_code})")
            return True

        print(f"OpenCloud connectivity NG (status={status_code})")
        return False
    except Exception as e:
        print(f"Error while testing OpenCloud connectivity: {e}")
        return False


def _mkcol_one(endpoint: str, username: str, password: str, remote_dir: str) -> int | None:
    """
    Issue a single WebDAV MKCOL for remote_dir (relative to endpoint).
    Returns HTTP status code, or None if unparseable.
    """
    remote_url = f"{endpoint}{remote_dir.rstrip('/')}/"
    curl_cmd = [
        "curl", "-sS", "-i",
        "-X", "MKCOL",
        "-u", f"{username}:{password}",
        "-k", remote_url,
    ]
    print(f"Create remote directory: MKCOL {remote_url}")
    result = subprocess.run(curl_cmd, capture_output=True, text=True)
    print("\n===== MKCOL output =====")
    print("stdout:")
    print(result.stdout)
    if result.stderr:
        print("\nstderr:")
        print(result.stderr)
    print("===== end of output =====\n")

    response_lines = result.stdout.strip().split("\n")
    status_line = next((line for line in response_lines if line.startswith("HTTP/")), None)
    if not status_line:
        print("Could not find HTTP status line for MKCOL")
        return None
    print(f"MKCOL response: {status_line}")
    parts = status_line.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def create_remote_directory(remote_dir: str) -> bool:
    """
    Create a directory on OpenCloud via WebDAV MKCOL, including missing parents.
    OpenCloud returns 409 when a parent is missing — treat that as failure.
    Already-exists is 405 (success). Created is 201 (success).
    """
    try:
        config = load_opencloud_config()
        endpoint = config["endpoint"]
        if not endpoint.endswith("/"):
            endpoint += "/"

        parts = [p for p in remote_dir.strip("/").split("/") if p]
        if not parts:
            print("Empty remote_dir; nothing to create")
            return True

        cumulative = []
        for part in parts:
            cumulative.append(part)
            rel = "/".join(cumulative)
            status_code = _mkcol_one(endpoint, config["username"], config["password"], rel)
            if status_code is None:
                return False
            if status_code == 201:
                print(f"Successfully created remote directory: {rel}/")
                continue
            if status_code == 405:
                print(f"Remote directory already exists (status=405): {rel}/")
                continue
            if status_code == 409:
                print(
                    f"MKCOL failed for {rel}/ (status=409; parent missing or conflict)"
                )
                return False
            print(f"MKCOL failed for {rel}/ (status code: {status_code})")
            return False

        return True

    except Exception as e:
        print(f"Error while creating remote directory: {e}")
        return False


def upload_file_to_opencloud(file_path: str, remote_path: str = None):
    """
    Upload a single file to OpenCloud via WebDAV PUT.
    """
    try:
        config = load_opencloud_config()

        if not os.path.exists(file_path):
            print(f"Error: file '{file_path}' not found")
            return False

        if remote_path is None:
            filename = os.path.basename(file_path)
            remote_path = f"{config['upload_folder']}{filename}"

        remote_url = f"{config['endpoint']}{remote_path}"

        print("Uploading to OpenCloud:")
        print(f"- local file: {file_path}")
        print(f"- remote URL: {remote_url}")
        print(f"- remote folder: {config['upload_folder']}")

        curl_cmd = [
            "curl", "-sS", "-i",
            "-X", "PUT",
            "-u", f"{config['username']}:{config['password']}",
            "--upload-file", file_path,
            "-k", remote_url,
        ]
        print(
            "Executing: curl -sS -i -X PUT -u 'USERNAME:PASSWORD' "
            f"--upload-file '{file_path}' -k '{remote_url}'"
        )

        result = subprocess.run(curl_cmd, capture_output=True, text=True)

        print("\n===== CURL output =====")
        print("stdout:")
        print(result.stdout)
        print("\nstderr:")
        print(result.stderr)
        print("===== end of output =====\n")

        response_lines = result.stdout.strip().split("\n")
        status_line = next((line for line in response_lines if line.startswith("HTTP/")), None)

        if status_line:
            print(f"Server response: {status_line}")
            status_parts = status_line.split()
            if len(status_parts) >= 2:
                try:
                    status_code = int(status_parts[1])
                    if 200 <= status_code < 300:
                        print(f"Upload succeeded: {remote_path} (status={status_code})")
                        return True
                    print(f"Upload failed: server returned error (status={status_code})")
                    return False
                except ValueError:
                    print(f"Failed to parse HTTP status code: {status_line}")
                    return False
            print(f"Invalid HTTP status line format: {status_line}")
            return False

        if result.returncode == 0:
            if "100.0%" in result.stderr:
                print("Upload succeeded (status unknown, but transfer completed).")
                return True
            print("Upload result unknown (no status and transfer not confirmed).")
            return False

        print(f"curl command failed (return code: {result.returncode})")
        return False

    except Exception as e:
        print(f"Error while uploading to OpenCloud: {e}")
        import traceback

        traceback.print_exc()
        return False


def upload_directory_to_opencloud(dir_path: str, delete_after_upload: bool = None):
    """
    Upload all files in a directory to OpenCloud.
    """
    try:
        config = load_opencloud_config()

        if not os.path.isdir(dir_path):
            print(f"Error: directory '{dir_path}' not found")
            return False

        if delete_after_upload is None:
            delete_after_upload = config.get("delete_after_upload", False)

        dir_name = os.path.basename(os.path.normpath(dir_path))
        remote_dir = f"{config['upload_folder']}{dir_name}/"

        print(f"Remote directory: {remote_dir}")

        if not create_remote_directory(remote_dir):
            print(f"Error: failed to create remote directory '{remote_dir}'")
            return False

        files = [f for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]

        if not files:
            print(f"Warning: directory '{dir_path}' has no files")
            return False

        upload_success = True
        uploaded_files = []

        for filename in files:
            file_path = os.path.join(dir_path, filename)
            remote_path = f"{remote_dir}{filename}"

            success = upload_file_to_opencloud(file_path, remote_path)

            if success:
                uploaded_files.append(file_path)
            else:
                upload_success = False

        if upload_success and delete_after_upload and uploaded_files:
            print("Deleting successfully uploaded files...")
            for file_path in uploaded_files:
                try:
                    os.remove(file_path)
                    print(f"Deleted file: {file_path}")
                except Exception as e:
                    print(f"Error while deleting file: {e}")

            if not os.listdir(dir_path):
                try:
                    os.rmdir(dir_path)
                    print(f"Deleted empty directory: {dir_path}")
                except Exception as e:
                    print(f"Error while deleting directory: {e}")

        return upload_success

    except Exception as e:
        print(f"Error while uploading directory to OpenCloud: {e}")
        return False


def upload_pdf_to_opencloud(pdf_path: str, delete_after_upload: bool = None):
    """
    Upload a single PDF file to OpenCloud.
    """
    try:
        config = load_opencloud_config()

        if not os.path.isfile(pdf_path):
            print(f"Error: PDF file '{pdf_path}' not found")
            return False

        if delete_after_upload is None:
            delete_after_upload = config.get("delete_after_upload", False)

        pdf_filename = os.path.basename(pdf_path)
        remote_path = f"{config['upload_folder']}{pdf_filename}"
        success = upload_file_to_opencloud(pdf_path, remote_path)

        if success and delete_after_upload:
            try:
                os.remove(pdf_path)
                print(f"Deleted local PDF: {pdf_path}")
            except Exception as e:
                print(f"Error while deleting local PDF: {e}")

        return success

    except Exception as e:
        print(f"Error while uploading PDF to OpenCloud: {e}")
        return False
