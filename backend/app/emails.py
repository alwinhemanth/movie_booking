"""What the site's emails say. Each function returns (subject, plain text, HTML).

The HTML is written for email programs, which understand far less than browsers do: the layout
is tables with the styles written on each element, and there are no images, links or scripts,
so nothing is loaded from anywhere and nothing can be blocked. Programs that honour a dark
colour scheme get one from the <style> block; the others ignore it. The plain text says the
same, for programs and people that do not show HTML.
"""
import html
from string import Template

from . import config

_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
_MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, 'Courier New', monospace"

# The colours are the site's own (frontend/src/styles.css). $-names are filled in below.
_LOGIN_CODE_HTML = Template("""\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>$subject</title>
<style>
  @media (prefers-color-scheme: dark) {
    .page { background-color: #111115 !important; }
    .card { background-color: #1d1d23 !important; border-color: #34343d !important; }
    .ink { color: #f2f2f5 !important; }
    .muted { color: #b0b0bb !important; }
    .code { background-color: #2b1319 !important; border-color: #7a2030 !important; color: #ff8a9b !important; }
    .rule { border-color: #34343d !important; }
  }
</style>
</head>
<body class="page" style="margin:0; padding:0; background-color:#f5f5f7;">
<!-- The line an inbox shows next to the subject. -->
<div style="display:none; max-height:0; max-width:0; overflow:hidden; opacity:0; color:transparent; mso-hide:all;">$preheader</div>
<table role="presentation" class="page" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f5f5f7" style="background-color:#f5f5f7;">
  <tr>
    <td align="center" style="padding:32px 16px;">
      <!--[if mso]><table role="presentation" width="480" cellpadding="0" cellspacing="0" border="0" align="center"><tr><td><![endif]-->
      <table role="presentation" class="card" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px; background-color:#ffffff; border:1px solid #e3e3e8; border-radius:12px;">
        <tr>
          <td bgcolor="#17171c" style="background-color:#17171c; border-radius:11px 11px 0 0; padding:18px 28px; font-family:$font; font-size:18px; font-weight:800; color:#ffffff;">&#127916; $site</td>
        </tr>
        <tr>
          <td style="padding:28px 28px 4px; font-family:$font;">
            <h1 class="ink" style="margin:0 0 8px; font-size:21px; line-height:1.3; font-weight:700; color:#1d1d23;">Your login code</h1>
            <p class="muted" style="margin:0; font-size:15px; line-height:1.55; color:#6b6b76;">Type this code into the $site login page to finish logging in.</p>
          </td>
        </tr>
        <tr>
          <td align="center" style="padding:22px 28px 18px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <!-- More padding on the left than the right: the letter spacing adds a gap after the last digit. -->
                <td class="code" align="center" bgcolor="#fdecee" style="background-color:#fdecee; border:1px solid #f3bcc5; border-radius:10px; padding:14px 22px 14px 32px; font-family:$mono; font-size:34px; line-height:1.2; font-weight:700; letter-spacing:10px; color:#9e0c24;">$code</td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td align="center" style="padding:0 28px 26px; font-family:$font;">
            <p class="ink" style="margin:0; font-size:15px; line-height:1.55; color:#1d1d23;">It works <strong>once</strong> and expires in <strong>$minutes&nbsp;minutes</strong>.</p>
          </td>
        </tr>
        <tr>
          <td class="rule muted" style="border-top:1px solid #e3e3e8; padding:18px 28px 22px; font-family:$font; font-size:13px; line-height:1.55; color:#6b6b76;">
            <strong class="ink" style="color:#1d1d23;">Didn&rsquo;t ask for this code?</strong> You can ignore this email: nobody can log in without it.<br>
            Only ever type the code into the $site login page. Nobody from $site will ask you for it.
          </td>
        </tr>
      </table>
      <!--[if mso]></td></tr></table><![endif]-->
      <!--[if mso]><table role="presentation" width="480" cellpadding="0" cellspacing="0" border="0" align="center"><tr><td><![endif]-->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px;">
        <tr>
          <td class="muted" align="center" style="padding:16px 28px 0; font-family:$font; font-size:12px; line-height:1.5; color:#6b6b76;">This email was sent because someone asked to log in to $site with this address.</td>
        </tr>
      </table>
      <!--[if mso]></td></tr></table><![endif]-->
    </td>
  </tr>
</table>
</body>
</html>
""")


def login_code(code: str, minutes: int) -> tuple[str, str, str]:
    """The email that carries a one-time login code."""
    site = config.SITE_NAME
    subject = f"{code} is your {site} login code"  # the code first, so a notification shows it
    text = (
        f"Your login code for {site} is:\n\n"
        f"    {code}\n\n"
        f"It works once and expires in {minutes} minutes.\n\n"
        "Didn't ask for this code? You can ignore this email: nobody can log in without it.\n"
        f"Only ever type the code into the {site} login page. Nobody from {site} will ask you for it.\n"
    )
    page = _LOGIN_CODE_HTML.substitute(
        subject=html.escape(subject), site=html.escape(site), code=html.escape(code), minutes=minutes,
        preheader=html.escape(f"It works once and expires in {minutes} minutes."),
        font=_FONT, mono=_MONO,
    )
    return subject, text, page
