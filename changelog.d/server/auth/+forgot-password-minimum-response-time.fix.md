- **Forgot password response time (`forgot-password/`, `VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS`)**:
    - The forgot password endpoint now answers no sooner than `VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS` after a request arrives, 1 second by default. Before, building and sending the email made a request for an existing account answer later than one for an unknown address, which revealed which addresses have accounts.
      _If your mail server can take longer than the minimum, send email through the VDQ, or raise the setting._
