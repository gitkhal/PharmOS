# PharmOS 2.1

PharmOS is a local pharmacy management application for inventory control, point-of-sale transactions, patient and prescription records, purchasing, and demand-based stock planning. It uses Python, Django, SQLite, HTML, CSS and JavaScript. All operational records are stored in a local database. See the [PharmOS portfolio](docs/PharmOS.pdf) for an overview.

## 1. System requirements

- Windows 10 or 11 (the supplied launch scripts use PowerShell), or another operating system with Python and a terminal.
- Python 3.10 or later; install Python with the PATH option enabled. Verify with `python --version` (or `python3 --version` on macOS/Linux).
- A modern web browser.
- Internet access for initial dependency installation. After installation, the core application and local assistant commands work offline.
- Optional: a valid Gemini API key and internet access for natural-language assistant requests.

Exact Python package versions are specified in `requirements.txt`. No separate database server, Node.js installation, or web server is required.

## 2. Installation and launch (Windows)

1. On GitHub, choose **Code → Download ZIP**, then extract it to a writable folder such as your Desktop. The default folder is `PharmOS-main`; it contains `manage.py` and `requirements.txt`. No database is shipped.
2. Open PowerShell. For a Desktop extraction, run the command below, adjusting the path if you extracted elsewhere or your Desktop is in OneDrive:

   ```powershell
   cd "$HOME\Desktop\PharmOS-main"
   ```

3. Install dependencies and verify the installation:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1
   ```

   This creates an isolated `.venv`, installs the required packages, applies database migrations, checks configuration and migrations, creates the local SQLite database and seeds it if empty, and runs automated tests. Existing records are preserved.
4. Start the local server:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Start.ps1
   ```

   Alternatively, double-click `Open PharmOS.cmd`. If the virtual environment does not exist, the launcher runs setup first.
5. Once the server reports that it is running, open **http://127.0.0.1:8001/** in your browser.
6. Keep the server terminal open. Press `Ctrl+C` to stop it. On subsequent launches, only the start command is required.

The execution-policy option applies to the launched PowerShell process, not the system-wide policy.

## 3. Manual installation (Windows, macOS and Linux)

From the extracted PharmOS directory, create a virtual environment:

```text
python -m venv .venv
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_data
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001 --noreload
```

On macOS/Linux (use `python3` if `python` is unavailable):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_data
.venv/bin/python manage.py runserver 127.0.0.1:8001 --noreload
```

Open http://127.0.0.1:8001/ after startup. All commands must be run from the directory containing `manage.py`.

## 4. Initial accounts and records

| Username | Initial password | Role |
|---|---|---|
| `pharmacist1` | `1234` | Lead pharmacist / administrative access |
| `pharmacist2` | `1234` | Pharmacist / operational access |

Setup creates `db.sqlite3` locally and the `seed_data` command populates an empty database with fictional records dated relative to the day it runs. Existing operational records are preserved.

Both roles can perform routine operations. Lead pharmacists additionally manage dispensing policies, place or approve purchase orders, cancel eligible orders, manage accounts and download database backups. Both roles can change their own password. Change initial passwords before entering real information.

## 5. Using PharmOS

### Dashboard

Review live product counts, low-stock and near-expiry alerts, current-day sales, recent receipts, a seven-day sales chart, stock recommendations and pending valid prescriptions. Use linked records to open the corresponding workspace.

### Inventory

Search by product name, barcode, category or batch. Filter stock by low-stock, expiring or expired status. Create or edit products, assign suppliers, receive batches, and adjust quantities with a reason. Each product has a unique barcode shared by all its batches. A batch has its own number, expiry date and quantity. Expired stock is excluded from sellable inventory. Conflicting expiry dates for an existing batch and negative quantities are rejected.

### Sales / POS

Search or scan a product barcode, enter a quantity and add it to the cart. The cart previews first-expiry-first-out (FEFO) allocation across eligible batches. Select a patient and a valid prescription when required. Complete the sale to deduct stock and create a receipt. The server rechecks stock, prescription validity and configured rolling 30-day dispensing limits before completing a transaction. Expired batches and insufficient stock are rejected. Receipts can be reviewed in sales history and printed or saved as PDF through the browser print dialog.

### Patients

Register or update patient records, view purchase history and record prescriptions with a unique reference, patient, product, quantity, prescriber, issue date and validity date. Open an eligible prescription to prepare a sale. An authorization cannot be reused after dispensing, and invalid, expired or cancelled prescriptions cannot be used. Records are maintained by pharmacists; there is no separate patient login.

### Suppliers & Orders

Maintain supplier contact details and delivery lead times. Create a draft purchase order, add products from the selected supplier and review quantities and costs. A lead pharmacist can place an eligible draft or cancel an eligible order. Receive products against placed orders by entering batch number, expiry date and quantity. Partial deliveries increase inventory and reduce the outstanding quantity. When all lines are received, the order becomes received. Orders are recorded locally; they are not transmitted to suppliers.

### Smart Stock

Choose a historical sales window of 7–90 complete days (default 30), then select Recalculate. Actionable displays products with positive reorder quantities; All products displays the full list. Expand Why this quantity? to inspect each calculation. Select eligible recommendations and create supplier-grouped drafts, or place them directly using a lead pharmacist account. Recommendations are recomputed at submission to account for changed stock and outstanding orders.

### Settings

Change your password. Lead pharmacists can create accounts, activate or deactivate eligible accounts and download a SQLite backup. Sign out when finished.

## 6. Smart Stock calculations

For each product, the application calculates:

| Value | Calculation |
|---|---|
| Daily demand | Units sold in selected complete days / number of days |
| Next 30 days | Daily demand × 30, rounded up |
| Days of stock | Sellable stock / daily demand, if demand is positive |
| Stock target | Round up(daily demand × (supplier lead time + 14 days)) + reorder threshold |
| Suggested purchase | Maximum of zero and (target − sellable stock − outstanding units) |
| Estimated cost | Suggested purchase × unit purchase cost |
| Days until order | Maximum of zero and round down((sellable stock − reorder threshold) / daily demand − lead time), when demand is positive |

Outstanding units include unreceived quantities on draft and placed orders. The stock target includes the delivery period, 14 days of additional coverage and the product's reserve threshold. With no sales history, recommendations use the reorder threshold instead of a demand rate. A product without a supplier cannot generate a purchase order. A product is High risk if sellable stock is at or below its threshold or will not cover the lead time; otherwise a positive reorder recommendation is Watch, and remaining products are Normal.

These estimates are based on recorded sales and are not guarantees of future demand.

## 7. PharmOS Assistant

Use the floating assistant button while signed in. Local commands require no external connection. They use the same database operations, permissions and validation as the regular interface.

### Common commands

| Command | Result |
|---|---|
| `help` | Show available examples |
| `stock Panadol` | Show stock and batch quantities |
| `low stock` | List products at or below their thresholds |
| `expiring` | List near-expiry stock |
| `expired` | List expired stock |
| `today sales` | Show today's completed sales and revenue |
| `forecast 100003 days=30` | Calculate purchasing recommendations for a barcode |
| `forecast all days=30` | List actionable recommendations |
| `draft 100003 days=30` | Create supplier-grouped draft orders |
| `reorder 100003 days=30` | Place orders directly (lead pharmacist only) |
| `cart_add search=100002 quantity=2` | Add two units to the sale cart |
| `cart_clear` | Clear the cart |
| `checkout` | Submit the cart for validation and completion |
| `open patients` | Open the patient workspace |
| `product id=1` | Open a product record by database ID |

Use quotes for values containing spaces, for example `stock product="Vitamin D"`. Database IDs are distinct from barcodes. Use the actual record IDs from the interface. Common pages for `open` include dashboard, inventory, pos, patients, orders, smart, settings and sales. Record links include product, patient, order and receipt.

### Additional command fields

The following actions accept named `key=value` arguments. An `id` identifies the existing record to act on where required. Required fields and permissions are enforced by the same forms and service functions used by the interface.

| Action | Accepted fields |
|---|---|
| `add_product` | name, barcode, category, price, cost, low_stock_threshold, requires_prescription, max_units_30_days, max_sales_30_days, supplier |
| `edit_product` | id, and the product fields above |
| `receive` | id (product), number, expiry, quantity |
| `adjust` | id (batch), quantity, reason |
| `add_patient` | name, phone, date_of_birth, notes |
| `edit_patient` | id, and the patient fields above |
| `record_rx` | id (patient), reference, product, prescriber, quantity, issued, valid_until |
| `cancel_rx` | id (prescription) |
| `cart_add` | search or product_id, quantity |
| `cart_remove` | product_id |
| `cart_clear` | None |
| `checkout` | patient, prescription, when applicable |
| `add_supplier` | name, contact, phone, email, lead_days |
| `edit_supplier` | id, and the supplier fields above |
| `new_order` | supplier, note |
| `order_line` | id (order), product, quantity |
| `remove_line` | id (order line) |
| `approve_order` | id (order) |
| `cancel_order` | id (order) |
| `receive_order` | id (order line), number, expiry, quantity |
| `toggle_account` | id (account) |

Dates use `YYYY-MM-DD`. Account creation, password changes and backup downloads are performed through the regular interface. Administrative operations require the appropriate role.

### Optional natural-language requests

The optional Gemini integration translates a request into an allowed PharmOS command. It requires a separately obtained API key and an available model. No API credential is included in this archive. Set the environment variables in the same terminal used to start the server:

```powershell
$env:GEMINI_API_KEY = 'YOUR_OWN_KEY'
$env:GEMINI_MODEL = 'gemini-3.1-flash-lite'
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start.ps1
```

On macOS/Linux, set the equivalent environment variables with `export` before running the manual start command. The default model is `gemini-3.1-flash-lite`; an alternative supported model can be configured through `GEMINI_MODEL`.

Prefix a request with `ask:`, for example:

```text
ask: Which products should I restock?
ask: How much did we sell today?
ask: Calculate a 30-day reorder recommendation for Panadol.
```

Only the request and command grammar are sent to the external service, not the application database. Do not include names, patient identifiers, passwords or confidential information in these requests. Requests that propose a write require explicit confirmation using Run action. The server still enforces all permissions and validations. If the service is unavailable, use the local commands above. No external service is necessary for the other workspaces.

## 8. Data storage and maintenance

- `db.sqlite3` contains operational records. Changes persist between restarts.
- `.secret_key` is generated locally on first launch. It is not included in the archive. Keep it private.
- To back up, use Settings while signed in as a lead pharmacist, or stop the server and copy the database to a safe location.
- To restore, stop the server, retain a separate copy of the current database and replace `db.sqlite3` with the backup. Start the server to apply any required migrations.
- To start with a fresh set of initial records, stop the server, rename the existing database to a backup, then run `manage.py migrate` and `manage.py seed_data` using the virtual environment. Never remove the only copy of a database containing important information.

For development and verification, use the virtual environment's Python executable (shown below for Windows):

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
```

The test suite uses a separate temporary database and does not overwrite the saved operational records.

## 9. Source layout

| Path | Contents |
|---|---|
| `manage.py` | Django command entry point |
| `config/` | Application configuration, routing and server interfaces |
| `core/models.py` | Database records and relationships |
| `core/forms.py` | Form fields and validation |
| `core/urls.py` | Workspace and operation routes |
| `core/views/` | Request handlers and page rendering |
| `core/services/stock.py` | Inventory and batch handling |
| `core/services/sales.py` | FEFO allocation, sales checks and transaction processing |
| `core/services/forecast.py` | Demand, stock targets and reorder timing |
| `core/services/orders.py` | Supplier grouping, purchasing and receiving |
| `core/chat.py` | Assistant commands and optional external interpreter |
| `core/templates/core/` | Interface templates |
| `core/static/core/` | Styles, logo and browser interactions |
| `core/migrations/` | Database schema history |
| `core/management/commands/seed_data.py` | Fictional initial data generation |
| `core/tests.py` | Automated regression tests |
| `Setup.ps1`, `Start.ps1`, `Gemini.ps1` | Windows installation and launch helpers |
| `requirements.txt` | Required Python packages |

## 10. Troubleshooting

| Problem | Resolution |
|---|---|
| Python is not recognized | Install Python 3.10 or later, enable PATH, and reopen the terminal. |
| Cannot find manage.py | Change into the extracted PharmOS directory. |
| Missing Django or dependencies | Run `Setup.ps1` or install `requirements.txt` inside the virtual environment. |
| Browser cannot connect | Confirm the server is running, then open http://127.0.0.1:8001/. |
| Port 8001 already in use | Stop the other server or use `manage.py runserver 127.0.0.1:8002 --noreload` and open the matching URL. |
| Database busy | Close other running instances and retry. |
| Initial records missing | Run migrations followed by `seed_data` on the empty database. |
| Natural-language requests unavailable | Check the API key, model, network and service availability; restart after changing environment variables. Use local commands without external access. |
| An operation is rejected | Review the validation message, record status, entered quantities and account permissions. |

## 11. Operational boundaries

This application is configured for local evaluation and development only. Do not expose the development server to the public Internet. Included records and dispensing limits are fictional, and the application is not a substitute for clinical prescription verification or professional judgment. It does not process payments, send orders to suppliers, or provide medical advice. Before deployment with real records, review security, authentication, backups, regulatory requirements and dispensing policies.
