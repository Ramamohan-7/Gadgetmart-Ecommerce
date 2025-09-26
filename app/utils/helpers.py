# Common helper functions (validators, formatters)
from urllib.parse import urlparse, urljoin
from flask import request


def is_safe_redirect_url(target):
    """
    Checks if a URL is safe for redirection, preventing open redirect attacks.
    """
    # Get the URL of the current request
    host_url = urlparse(request.host_url)
    
    # Create a test URL by joining the current host with the target
    redirect_url = urlparse(urljoin(request.host_url, target))
    
    # Check if the scheme is http or https and the netloc (domain) is the same
    return (
        redirect_url.scheme in ("http", "https")
        and host_url.netloc == redirect_url.netloc
    )