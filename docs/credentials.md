# Credentials

How to get the access each path needs, from a Google account to a working pull. The steps and menu names come from
Google's documentation as read on 17 December 2026. Google renames menus from time to time. If a label has moved,
the linked page has the current one.

Never commit a credential file. The `.gitignore` file excludes `client_secret.json`, `service_account.json`,
`credentials.json`, `token.json` and `.env` files. If you use an agent, it must not open or print them.
[AGENTS.md](../AGENTS.md) says so.

## Which credential for which path

| Path | Credential | File in `GSC-setup/` | Search Console access |
|---|---|---|---|
| API, signing in as yourself | OAuth client | `client_secret.json`, then `token.json` after the first sign-in | Your own account, as a user of the property |
| API, without a browser | Service account | `service_account.json` | The service account added as a user of the property |
| BigQuery to local | Service account | `service_account.json` | None. It reads the export in BigQuery |
| BigQuery only, with the toolkit | Your own Google Cloud sign-in through the `bq` command line | None | None. It reads the export in BigQuery |

`basic_gsc_pull.py` picks the method with `AUTH_METHOD` at the top of the file: `"service_account"` (the default) or
`"oauth"`. Both ask for one scope only: `webmasters.readonly`.

Most people with one site use OAuth. It needs no admin steps in Search Console.

## 1. A Google Cloud project with the Search Console API

Every path starts here.

1. Open the [Google Cloud console](https://console.cloud.google.com/) and create a project, or pick one you have.
2. Enable the Search Console API for the project. Its service name is `searchconsole.googleapis.com`: the pull
   script calls `build("searchconsole", "v1")`. Search for "Search Console" in **APIs & Services > Library**.

Source: [Search Console API prerequisites](https://developers.google.com/webmaster-tools/v1/prereqs).

## 2. OAuth: sign in as yourself

First set up the consent screen. Google now calls this area **Google Auth platform**.

1. Go to **Menu > Google Auth platform > Branding**. Click **Get Started** if it is not set up yet.
2. Under **App Information**, enter an **App name** and a **User support email**. Click **Next**.
3. Under **Audience**, select **External**, or **Internal** if you use Google Workspace and the property belongs to
   your organisation. Click **Next**.
4. Under **Contact Information**, enter an **Email address**. Click **Next**.
5. Under **Finish**, agree to the Google API Services User Data Policy. Click **Continue**, then **Create**.
6. For **External**: click **Audience**. Under **Test users**, click **Add users**, enter the Google account that
   can see your Search Console property and click **Save**.

Then make the client:

1. Go to **Menu > Google Auth platform > Clients** and click **Create Client**.
2. Click **Application type > Desktop app**, give it a name and click **Create**.
3. Download the client's JSON file. Save it as `GSC-setup/client_secret.json`.
4. Set `AUTH_METHOD = "oauth"` in `GSC-setup/basic_gsc_pull.py`.

The first pull opens your browser to sign in and writes `GSC-setup/token.json`. Sign in with the account you added
as a test user. That account must be a user of the Search Console property.

**The 7-day sign-in.** An External app in **Testing** status gets a sign-in that expires 7 days after you give
consent. If a pull stops with a refresh error a week later, delete `GSC-setup/token.json` and run the pull again to
sign in again.

Sources: [Configure the OAuth consent screen](https://developers.google.com/workspace/guides/configure-oauth-consent),
[Create credentials](https://developers.google.com/workspace/guides/create-credentials),
[Manage app audience](https://support.google.com/cloud/answer/15549945),
[Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration).

## 3. Service account: no browser

Make the account and its key:

1. Go to **Menu > IAM & Admin > Service Accounts** and select the project.
2. Click **Create service account**, enter a name and click **Done**. Note the service account's email address.
3. Click the service account's email address, then the **Keys** tab.
4. Click **Add key > Create new key**, select **JSON** and click **Create**.
5. Save the file as `GSC-setup/service_account.json`. Google's guide warns that this file is the only copy of the key.

For the **API path**, the service account must be a user of the property:

1. In Search Console, open the property and go to **Settings > Users and permissions**. Only an owner sees this.
2. Click **Add user** and enter the service account's email address.
3. Choose **Restricted user**. It gives view rights, which is all the pull needs.

Google's help page on users does not mention service accounts. If Search Console does not accept the address, use
the OAuth path.

For the **BigQuery to local path**, give the service account these roles in **IAM & Admin**:

| Role | Where | What it allows |
|---|---|---|
| BigQuery Data Viewer (`roles/bigquery.dataViewer`) | The export dataset | Read the tables |
| BigQuery Job User (`roles/bigquery.jobUser`) | The project | Run queries. This role can only be granted on a project |

Nothing more is needed.

Sources: [Create credentials](https://developers.google.com/workspace/guides/create-credentials),
[Managing owners, users and permissions](https://support.google.com/webmasters/answer/7687615),
[BigQuery access control](https://cloud.google.com/bigquery/docs/access-control).

## 4. The bulk export to BigQuery

Only for the BigQuery paths. A property owner sets it up once. The project needs billing turned on. BigQuery storage
and queries cost money above the free tier.

In the Google Cloud console:

1. Switch to the project you want the export in.
2. In **APIs & Services > Enabled APIs & Services**, make sure **BigQuery API** and **BigQuery Storage API** are
   enabled.
3. Go to **IAM and Admin** and click **Grant access**. Under **New principals**, enter
   `search-console-data-export@system.gserviceaccount.com`.
4. Give it **BigQuery Job User** on the project and **BigQuery Data Editor**. Click **Save**.

In Search Console:

1. Go to **Settings > Bulk data export**.
2. Enter the **Cloud project ID**. Use the ID, not the project number.
3. Set the dataset name and its location. The name must start with `searchconsole`. Click **Continue**.

The first export can take up to 48 hours. For history from before the export started, use the API pull.

Source: [Start a new bulk data export](https://support.google.com/webmasters/answer/12917675).

## 5. BigQuery from your own machine with the toolkit

With `"engine": "bigquery"` in the config, the toolkit runs queries through the `bq` command line, signed in as you.

1. Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install). It includes `bq`.
2. Run `gcloud init`. It opens your browser to sign in and lets you pick the project.
3. Your account needs BigQuery Data Viewer on the export dataset and BigQuery Job User on the project.

The toolkit dry-runs every query first and stops above `cost_limit_gb` in the config, 20GB by default.
`ask <playbook> --estimate` gives a playbook's total size before it runs.

## Bing Webmaster Tools

The Bing pull needs an API key from Bing Webmaster Tools, under **Settings > API access**. Put it in the
`BING_WEBMASTER_API_KEY` environment variable. The Bing pull is experimental. See the README.
