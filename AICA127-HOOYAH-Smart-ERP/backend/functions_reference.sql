-- Reference export of deployed function definitions. NOT a migration; do not execute as a standalone script.

CREATE OR REPLACE FUNCTION public.current_app_role()
 RETURNS app_role
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
    SELECT role
      FROM public.user_profiles
     WHERE id = auth.uid()
       AND is_active = true
     LIMIT 1;
$function$;

CREATE OR REPLACE FUNCTION public.fn_after_fg_tx()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_sku TEXT;
    v_batch public.production_batches%ROWTYPE;
    v_rm_part NUMERIC(14,2);
    v_lab_part NUMERIC(14,2);
    v_oh_part NUMERIC(14,2);
BEGIN
    SELECT sku INTO v_sku FROM public.finished_products WHERE id = NEW.product_id;

    IF NEW.tx_type = 'OPENING' THEN
        PERFORM public.fn_post_balanced_journal(
            'fg-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_FG', NEW.id,
            'Opening finished socks ' || v_sku, '1210', '3000', NEW.cogs_amount_inr, NULL, NULL, NEW.notes
        );
    ELSIF NEW.tx_type = 'PRODUCTION_ADD' THEN
        IF NEW.production_batch_id IS NOT NULL THEN
            SELECT * INTO v_batch FROM public.production_batches WHERE id = NEW.production_batch_id;
            v_rm_part := LEAST(COALESCE(v_batch.standard_rm_cost_for_good_pairs_inr, 0), NEW.cogs_amount_inr);
            v_lab_part := LEAST(COALESCE(v_batch.absorbed_labour_inr, 0), GREATEST(NEW.cogs_amount_inr - v_rm_part, 0));
            v_oh_part := GREATEST(NEW.cogs_amount_inr - v_rm_part - v_lab_part, 0);

            IF v_rm_part > 0 THEN
                PERFORM public.fn_post_balanced_journal(
                    'fg-brm-' || NEW.id::text, NEW.tx_timestamp::date, 'BATCH_RM_FG', NEW.id,
                    'Batch ' || v_batch.batch_number || ' RM->FG ' || v_sku, '1210', '1300', v_rm_part, NULL, NULL, NEW.notes
                );
            END IF;
            IF v_lab_part > 0 THEN
                PERFORM public.fn_post_balanced_journal(
                    'fg-blab-' || NEW.id::text, NEW.tx_timestamp::date, 'BATCH_LABOUR', NEW.id,
                    'Batch ' || v_batch.batch_number || ' Labour Absorbed', '1210', '5290', v_lab_part, NULL, NULL, NEW.notes
                );
            END IF;
            IF v_oh_part > 0 THEN
                PERFORM public.fn_post_balanced_journal(
                    'fg-boh-' || NEW.id::text, NEW.tx_timestamp::date, 'BATCH_OH', NEW.id,
                    'Batch ' || v_batch.batch_number || ' Prod OH Absorbed', '1210', '5490', v_oh_part, NULL, NULL, NEW.notes
                );
            END IF;
        ELSE
            PERFORM public.fn_post_balanced_journal(
                'fg-' || NEW.id::text, NEW.tx_timestamp::date, 'PRODUCTION_OUTPUT', NEW.id,
                'Provisional socks output ' || v_sku, '1210', '1300', NEW.cogs_amount_inr, NULL, NULL, NEW.notes
            );
        END IF;
    ELSIF NEW.tx_type = 'SALE_DISPATCH' AND NEW.sales_invoice_id IS NULL THEN
        PERFORM set_config('hooyah.posting_context', '1', true);
        UPDATE public.customers SET total_sales_inr = total_sales_inr + NEW.total_amount_inr WHERE id = NEW.customer_id;
        PERFORM public.fn_post_balanced_journal(
            'fg-rev-' || NEW.id::text, NEW.tx_timestamp::date, 'SALES_REVENUE', NEW.id,
            'Sales Revenue ' || v_sku, '1100', '4000', NEW.total_amount_inr, 'CUSTOMER', NEW.customer_id, NEW.notes
        );
        PERFORM public.fn_post_balanced_journal(
            'fg-cogs-' || NEW.id::text, NEW.tx_timestamp::date, 'SALES_COGS', NEW.id,
            'COGS ' || v_sku, '5000', '1210', NEW.cogs_amount_inr, NULL, NULL, NEW.notes
        );
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_after_fin_tx()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_acct_code TEXT;
    v_exp_dr TEXT;
BEGIN
    PERFORM set_config('hooyah.posting_context', '1', true);
    v_acct_code := CASE NEW.account
        WHEN 'BANK' THEN '1010'
        WHEN 'CASH' THEN '1000'
        WHEN 'OWNER_PERSONAL' THEN '3010'
    END;

    IF NEW.tx_type = 'OPENING_BANK' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_BANK', NEW.id, 'Opening bank', '1010', '3000', NEW.amount_inr, NULL, NULL, NEW.notes);
    ELSIF NEW.tx_type = 'OPENING_CASH' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_CASH', NEW.id, 'Opening cash', '1000', '3000', NEW.amount_inr, NULL, NULL, NEW.notes);
    ELSIF NEW.tx_type = 'OPENING_OTHER_ASSET' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_ASSET', NEW.id, 'Opening other asset: ' || NEW.party_name, '1500', '3000', NEW.amount_inr, NULL, NULL, NEW.notes);
    ELSIF NEW.tx_type = 'OPENING_OTHER_LIABILITY' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_LIAB', NEW.id, 'Opening other liability: ' || NEW.party_name, '3000', '2300', NEW.amount_inr, NULL, NULL, NEW.notes);
    ELSIF NEW.tx_type = 'CUSTOMER_RECEIPT' THEN
        UPDATE public.customers SET total_collected_inr = total_collected_inr + NEW.amount_inr WHERE id = NEW.customer_id;
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'CUSTOMER_RECEIPT', NEW.id, 'Customer collection: ' || NEW.party_name, v_acct_code, '1100', NEW.amount_inr, 'CUSTOMER', NEW.customer_id, NEW.notes);
    ELSIF NEW.tx_type = 'CUSTOMER_ADVANCE' THEN
        UPDATE public.customers SET total_advance_received_inr = total_advance_received_inr + NEW.amount_inr WHERE id = NEW.customer_id;
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'CUSTOMER_ADVANCE', NEW.id, 'Customer advance: ' || NEW.party_name, v_acct_code, '2200', NEW.amount_inr, 'CUSTOMER', NEW.customer_id, NEW.notes);
    ELSIF NEW.tx_type = 'SUPPLIER_PAYMENT' THEN
        UPDATE public.suppliers SET total_paid_inr = total_paid_inr + NEW.amount_inr WHERE id = NEW.supplier_id;
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'SUPPLIER_PAYMENT', NEW.id, 'Supplier payment (' || NEW.account::text || '): ' || NEW.party_name, '2000', v_acct_code, NEW.amount_inr, 'SUPPLIER', NEW.supplier_id, NEW.notes);
    ELSIF NEW.tx_type = 'SUPPLIER_ADVANCE' THEN
        UPDATE public.suppliers SET total_advance_paid_inr = total_advance_paid_inr + NEW.amount_inr WHERE id = NEW.supplier_id;
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'SUPPLIER_ADVANCE', NEW.id, 'Supplier advance (' || NEW.account::text || '): ' || NEW.party_name, '1410', v_acct_code, NEW.amount_inr, 'SUPPLIER', NEW.supplier_id, NEW.notes);
    ELSIF NEW.tx_type = 'SALARY_ADVANCE' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'SALARY_ADVANCE', NEW.id, 'Salary advance: ' || NEW.party_name, '1420', v_acct_code, NEW.amount_inr, 'EMPLOYEE', NEW.employee_id, NEW.notes);
    ELSIF NEW.tx_type = 'SALARY_PAYMENT' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'SALARY_PAYMENT', NEW.id, 'Salary paid: ' || NEW.party_name, '2400', v_acct_code, NEW.amount_inr, 'EMPLOYEE', NEW.employee_id, NEW.notes);
    ELSIF NEW.tx_type = 'MACHINERY_DEPRECIATION' THEN
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'MACHINERY_DEPRECIATION', NEW.id, 'Machinery depreciation: ' || NEW.party_name, '5100', '1510', NEW.amount_inr, NULL, NULL, NEW.notes);
    ELSIF NEW.tx_type = 'FACTORY_EXPENSE' THEN
        v_exp_dr := CASE WHEN NEW.expense_category = 'ADMIN_AND_SELLING' THEN '5310' ELSE '5100' END;
        PERFORM public.fn_post_balanced_journal('fin-' || NEW.id::text, NEW.tx_timestamp::date, 'FACTORY_EXPENSE', NEW.id, 'Expense (' || NEW.expense_category::text || '): ' || NEW.party_name, v_exp_dr, v_acct_code, NEW.amount_inr, NULL, NULL, NEW.notes);
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_after_rm_tx()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
BEGIN
    IF NEW.tx_type = 'OPENING' THEN
        PERFORM public.fn_post_balanced_journal(
            'rm-' || NEW.id::text, NEW.tx_timestamp::date, 'OPENING_RM', NEW.id,
            'Opening yarn stock ' || NEW.material_code, '1200', '3000', NEW.total_amount_inr, NULL, NULL, NEW.notes
        );
    ELSIF NEW.tx_type = 'PURCHASE_RECEIPT' AND NEW.purchase_invoice_id IS NULL THEN
        PERFORM set_config('hooyah.posting_context', '1', true);
        UPDATE public.suppliers SET total_purchased_inr = total_purchased_inr + NEW.total_amount_inr WHERE id = NEW.supplier_id;
        PERFORM public.fn_post_balanced_journal(
            'rm-' || NEW.id::text, NEW.tx_timestamp::date, 'PURCHASE_RECEIPT', NEW.id,
            'Yarn purchase ' || NEW.material_code, '1200', '2000', NEW.total_amount_inr, 'SUPPLIER', NEW.supplier_id, NEW.notes
        );
    ELSIF NEW.tx_type = 'ISSUE' THEN
        PERFORM public.fn_post_balanced_journal(
            'rm-' || NEW.id::text, NEW.tx_timestamp::date, 'MATERIAL_ISSUE', NEW.id,
            'Yarn issued at WAC to ' || COALESCE(NEW.machine_number, 'Floor') || ' (' || NEW.material_code || ')',
            '1300', '1200', NEW.total_amount_inr, NULL, NULL, NEW.notes
        );
    ELSIF NEW.tx_type = 'RETURN' THEN
        PERFORM public.fn_post_balanced_journal(
            'rm-' || NEW.id::text, NEW.tx_timestamp::date, 'MATERIAL_RETURN', NEW.id,
            'Yarn returned at original issue cost (' || NEW.material_code || ')',
            '1200', '1300', NEW.total_amount_inr, NULL, NULL, NEW.notes
        );
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_before_fg_tx()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_fg public.finished_products%ROWTYPE;
    v_new_qty INTEGER;
    v_new_val NUMERIC(14,2);
    v_new_wac NUMERIC(14,4);
    v_eff_cost NUMERIC(14,4);
    v_cogs NUMERIC(14,2);
BEGIN
    IF NEW.idempotency_key IS NOT NULL AND EXISTS (
        SELECT 1 FROM public.finished_goods_transactions WHERE idempotency_key = NEW.idempotency_key
    ) THEN
        RETURN NULL;
    END IF;

    IF auth.uid() IS NOT NULL THEN
        NEW.recorded_by_user_id := auth.uid();
    END IF;

    SELECT * INTO v_fg FROM public.finished_products WHERE id = NEW.product_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Finished product % does not exist.', NEW.product_id;
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    IF NEW.tx_type = 'SALE_DISPATCH' THEN
        IF v_fg.current_qty_pairs < NEW.quantity_pairs THEN
            RAISE EXCEPTION 'Negative stock blocked! Requested % pairs of %, only % pairs available.',
                NEW.quantity_pairs, v_fg.sku, v_fg.current_qty_pairs;
        END IF;

        IF COALESCE(NEW.unit_price_inr, 0) = 0 THEN
            NEW.unit_price_inr := v_fg.selling_price_per_pair_inr;
        END IF;
        IF COALESCE(NEW.total_amount_inr, 0) = 0 THEN
            NEW.total_amount_inr := round(NEW.quantity_pairs * NEW.unit_price_inr, 2);
        END IF;

        v_eff_cost := COALESCE(NULLIF(v_fg.current_wac_inr, 0), v_fg.standard_cost_per_pair_inr);
        v_new_qty := v_fg.current_qty_pairs - NEW.quantity_pairs;
        IF v_new_qty = 0 THEN
            v_cogs := v_fg.current_value_inr;
            v_new_val := 0;
        ELSE
            v_cogs := round(NEW.quantity_pairs * v_eff_cost, 2);
            v_new_val := GREATEST(v_fg.current_value_inr - v_cogs, 0);
        END IF;

        NEW.unit_cost_inr := round(v_eff_cost, 4);
        NEW.cogs_amount_inr := v_cogs;

        UPDATE public.finished_products
           SET current_qty_pairs = v_new_qty,
               current_value_inr = v_new_val,
               updated_at = now()
         WHERE id = NEW.product_id;
    ELSE
        v_eff_cost := COALESCE(NULLIF(NEW.unit_cost_inr, 0), NULLIF(v_fg.current_wac_inr, 0), v_fg.standard_cost_per_pair_inr);
        v_cogs := CASE WHEN COALESCE(NEW.cogs_amount_inr, 0) > 0 THEN round(NEW.cogs_amount_inr, 2) ELSE round(NEW.quantity_pairs * v_eff_cost, 2) END;
        v_new_qty := v_fg.current_qty_pairs + NEW.quantity_pairs;
        v_new_val := v_fg.current_value_inr + v_cogs;
        v_new_wac := CASE WHEN v_new_qty > 0 THEN round(v_new_val / v_new_qty, 4) ELSE v_eff_cost END;

        NEW.unit_cost_inr := round(v_eff_cost, 4);
        NEW.cogs_amount_inr := v_cogs;
        NEW.unit_price_inr := COALESCE(NULLIF(NEW.unit_price_inr, 0), v_fg.selling_price_per_pair_inr);
        NEW.total_amount_inr := v_cogs;

        UPDATE public.finished_products
           SET current_qty_pairs = v_new_qty,
               current_wac_inr = v_new_wac,
               current_value_inr = v_new_val,
               opening_qty_pairs = CASE WHEN NEW.tx_type = 'OPENING' THEN opening_qty_pairs + NEW.quantity_pairs ELSE opening_qty_pairs END,
               opening_value_inr = CASE WHEN NEW.tx_type = 'OPENING' THEN opening_value_inr + v_cogs ELSE opening_value_inr END,
               opening_wac_inr = CASE
                   WHEN NEW.tx_type = 'OPENING' AND (opening_qty_pairs + NEW.quantity_pairs) > 0
                   THEN round((opening_value_inr + v_cogs) / (opening_qty_pairs + NEW.quantity_pairs), 4)
                   ELSE opening_wac_inr
               END,
               updated_at = now()
         WHERE id = NEW.product_id;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_before_rm_tx()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_rm public.raw_materials%ROWTYPE;
    v_issue public.raw_material_transactions%ROWTYPE;
    v_prev_returned NUMERIC(12,3);
    v_latest_ts TIMESTAMPTZ;
    v_locked_at TIMESTAMPTZ;
    v_new_qty NUMERIC(12,3);
    v_new_val NUMERIC(14,2);
    v_new_wac NUMERIC(14,4);
    v_eff_rate NUMERIC(14,4);
    v_tx_val NUMERIC(14,2);
BEGIN
    IF NEW.idempotency_key IS NOT NULL AND EXISTS (
        SELECT 1 FROM public.raw_material_transactions WHERE idempotency_key = NEW.idempotency_key
    ) THEN
        RETURN NULL;
    END IF;

    IF auth.uid() IS NOT NULL THEN
        NEW.recorded_by_user_id := auth.uid();
        SELECT role INTO NEW.recorded_by_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
    END IF;

    SELECT * INTO v_rm FROM public.raw_materials WHERE code = NEW.material_code FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Raw material % does not exist.', NEW.material_code;
    END IF;

    IF NEW.tx_type <> 'OPENING' THEN
        SELECT approved_at INTO v_locked_at FROM public.opening_balance_batches WHERE is_locked = true LIMIT 1;
        IF v_locked_at IS NOT NULL AND NEW.tx_timestamp < LEAST(v_locked_at, TIMESTAMPTZ '2026-11-30 23:59:59+05:30') THEN
            RAISE EXCEPTION 'Unauthorized backdated transaction before approved opening cutoff is blocked.';
        END IF;
        SELECT MAX(tx_timestamp) INTO v_latest_ts FROM public.raw_material_transactions WHERE material_code = NEW.material_code;
        IF v_latest_ts IS NOT NULL AND NEW.tx_timestamp < v_latest_ts THEN
            RAISE EXCEPTION 'Backdated transaction for % blocked (chronological WAC integrity).', NEW.material_code;
        END IF;
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    IF NEW.tx_type = 'ISSUE' THEN
        IF v_rm.current_qty_kg < NEW.quantity_kg THEN
            RAISE EXCEPTION 'Negative stock blocked! Requested % kg of %, only % kg available.',
                NEW.quantity_kg, NEW.material_code, v_rm.current_qty_kg;
        END IF;

        v_eff_rate := COALESCE(NULLIF(v_rm.current_wac_inr, 0), v_rm.standard_rate_inr);
        v_new_qty := v_rm.current_qty_kg - NEW.quantity_kg;
        IF v_new_qty = 0 THEN
            v_tx_val := v_rm.current_value_inr;
            v_new_val := 0;
            v_new_wac := v_eff_rate;
        ELSE
            v_tx_val := round(NEW.quantity_kg * v_eff_rate, 2);
            v_new_val := GREATEST(v_rm.current_value_inr - v_tx_val, 0);
            v_new_wac := v_eff_rate;
        END IF;

        NEW.rate_inr := round(v_eff_rate, 4);
        NEW.total_amount_inr := v_tx_val;

        UPDATE public.raw_materials
           SET current_qty_kg = v_new_qty,
               current_wac_inr = round(v_new_wac, 4),
               current_value_inr = v_new_val,
               updated_at = now()
         WHERE code = NEW.material_code;

    ELSIF NEW.tx_type = 'RETURN' THEN
        SELECT * INTO v_issue
          FROM public.raw_material_transactions
         WHERE id = NEW.original_issue_tx_id AND tx_type = 'ISSUE'
           FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Material return must link to a valid original issue transaction.';
        END IF;
        IF v_issue.material_code <> NEW.material_code THEN
            RAISE EXCEPTION 'Return material % does not match original issue material %.', NEW.material_code, v_issue.material_code;
        END IF;

        SELECT COALESCE(SUM(quantity_kg), 0) INTO v_prev_returned
          FROM public.raw_material_transactions
         WHERE tx_type = 'RETURN' AND original_issue_tx_id = NEW.original_issue_tx_id;

        IF (v_prev_returned + NEW.quantity_kg) > v_issue.quantity_kg THEN
            RAISE EXCEPTION 'Excess return blocked! Issued % kg, previously returned % kg, requested % kg.',
                v_issue.quantity_kg, v_prev_returned, NEW.quantity_kg;
        END IF;

        v_eff_rate := v_issue.rate_inr;
        v_tx_val := CASE
            WHEN (v_prev_returned + NEW.quantity_kg) = v_issue.quantity_kg AND v_prev_returned = 0 THEN v_issue.total_amount_inr
            ELSE round(NEW.quantity_kg * v_eff_rate, 2)
        END;

        v_new_qty := v_rm.current_qty_kg + NEW.quantity_kg;
        v_new_val := v_rm.current_value_inr + v_tx_val;
        v_new_wac := CASE WHEN v_new_qty > 0 THEN round(v_new_val / v_new_qty, 4) ELSE v_eff_rate END;

        NEW.rate_inr := round(v_eff_rate, 4);
        NEW.total_amount_inr := v_tx_val;
        NEW.machine_number := COALESCE(v_issue.machine_number, NEW.machine_number);
        NEW.production_batch_id := COALESCE(NEW.production_batch_id, v_issue.production_batch_id);

        UPDATE public.raw_materials
           SET current_qty_kg = v_new_qty,
               current_wac_inr = v_new_wac,
               current_value_inr = v_new_val,
               updated_at = now()
         WHERE code = NEW.material_code;

    ELSE
        v_eff_rate := CASE
            WHEN NEW.tx_type = 'OPENING' AND COALESCE(NEW.rate_inr, 0) = 0 THEN v_rm.standard_rate_inr
            ELSE NEW.rate_inr
        END;
        IF NEW.tx_type = 'PURCHASE_RECEIPT' AND v_eff_rate <= 0 THEN
            RAISE EXCEPTION 'Purchase landed unit cost must be greater than 0.';
        END IF;

        v_tx_val := CASE WHEN COALESCE(NEW.total_amount_inr, 0) > 0 THEN NEW.total_amount_inr ELSE round(NEW.quantity_kg * v_eff_rate, 2) END;
        v_new_qty := v_rm.current_qty_kg + NEW.quantity_kg;
        v_new_val := v_rm.current_value_inr + v_tx_val;
        v_new_wac := CASE WHEN v_new_qty > 0 THEN round(v_new_val / v_new_qty, 4) ELSE v_eff_rate END;

        NEW.rate_inr := round(v_eff_rate, 4);
        NEW.total_amount_inr := v_tx_val;

        UPDATE public.raw_materials
           SET current_qty_kg = v_new_qty,
               current_wac_inr = v_new_wac,
               current_value_inr = v_new_val,
               opening_qty_kg = CASE WHEN NEW.tx_type = 'OPENING' THEN opening_qty_kg + NEW.quantity_kg ELSE opening_qty_kg END,
               opening_value_inr = CASE WHEN NEW.tx_type = 'OPENING' THEN opening_value_inr + v_tx_val ELSE opening_value_inr END,
               opening_wac_inr = CASE
                   WHEN NEW.tx_type = 'OPENING' AND (opening_qty_kg + NEW.quantity_kg) > 0
                   THEN round((opening_value_inr + v_tx_val) / (opening_qty_kg + NEW.quantity_kg), 4)
                   ELSE opening_wac_inr
               END,
               updated_at = now()
         WHERE code = NEW.material_code;
    END IF;

    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_guard_calculated_master_columns()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    IF COALESCE(current_setting('hooyah.posting_context', true), '') = '1' THEN
        RETURN NEW;
    END IF;

    IF TG_TABLE_NAME = 'raw_materials' THEN
        IF (NEW.opening_qty_kg IS DISTINCT FROM OLD.opening_qty_kg)
           OR (NEW.opening_wac_inr IS DISTINCT FROM OLD.opening_wac_inr)
           OR (NEW.opening_value_inr IS DISTINCT FROM OLD.opening_value_inr)
           OR (NEW.current_qty_kg IS DISTINCT FROM OLD.current_qty_kg)
           OR (NEW.current_wac_inr IS DISTINCT FROM OLD.current_wac_inr)
           OR (NEW.current_value_inr IS DISTINCT FROM OLD.current_value_inr)
           OR (NEW.latest_purchase_price_inr IS DISTINCT FROM OLD.latest_purchase_price_inr) THEN
            RAISE EXCEPTION 'Direct API modification of calculated inventory qty/WAC/value/latest price is prohibited. Use authorized RPCs.';
        END IF;
    ELSIF TG_TABLE_NAME = 'finished_products' THEN
        IF (NEW.opening_qty_pairs IS DISTINCT FROM OLD.opening_qty_pairs)
           OR (NEW.opening_wac_inr IS DISTINCT FROM OLD.opening_wac_inr)
           OR (NEW.opening_value_inr IS DISTINCT FROM OLD.opening_value_inr)
           OR (NEW.current_qty_pairs IS DISTINCT FROM OLD.current_qty_pairs)
           OR (NEW.current_wac_inr IS DISTINCT FROM OLD.current_wac_inr)
           OR (NEW.current_value_inr IS DISTINCT FROM OLD.current_value_inr) THEN
            RAISE EXCEPTION 'Direct API modification of calculated finished goods qty/WAC/value is prohibited.';
        END IF;
    ELSIF TG_TABLE_NAME = 'suppliers' THEN
        IF (NEW.opening_balance_payable_inr IS DISTINCT FROM OLD.opening_balance_payable_inr)
           OR (NEW.opening_advance_inr IS DISTINCT FROM OLD.opening_advance_inr)
           OR (NEW.total_purchased_inr IS DISTINCT FROM OLD.total_purchased_inr)
           OR (NEW.total_paid_inr IS DISTINCT FROM OLD.total_paid_inr)
           OR (NEW.total_advance_paid_inr IS DISTINCT FROM OLD.total_advance_paid_inr)
           OR (NEW.total_advance_adjusted_inr IS DISTINCT FROM OLD.total_advance_adjusted_inr) THEN
            RAISE EXCEPTION 'Direct API modification of supplier accumulated balances is prohibited.';
        END IF;
    ELSIF TG_TABLE_NAME = 'customers' THEN
        IF (NEW.opening_balance_receivable_inr IS DISTINCT FROM OLD.opening_balance_receivable_inr)
           OR (NEW.opening_advance_inr IS DISTINCT FROM OLD.opening_advance_inr)
           OR (NEW.total_sales_inr IS DISTINCT FROM OLD.total_sales_inr)
           OR (NEW.total_collected_inr IS DISTINCT FROM OLD.total_collected_inr)
           OR (NEW.total_advance_received_inr IS DISTINCT FROM OLD.total_advance_received_inr)
           OR (NEW.total_advance_adjusted_inr IS DISTINCT FROM OLD.total_advance_adjusted_inr) THEN
            RAISE EXCEPTION 'Direct API modification of customer accumulated balances is prohibited.';
        END IF;
    ELSIF TG_TABLE_NAME = 'employees' THEN
        IF (NEW.opening_advance_balance_inr IS DISTINCT FROM OLD.opening_advance_balance_inr)
           OR (NEW.total_advance_paid_inr IS DISTINCT FROM OLD.total_advance_paid_inr)
           OR (NEW.total_advance_recovered_inr IS DISTINCT FROM OLD.total_advance_recovered_inr) THEN
            RAISE EXCEPTION 'Direct API modification of employee advance balances is prohibited. Use authorized RPCs.';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_guard_locked_opening()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
DECLARE
    v_locked BOOLEAN;
    v_batch_id UUID;
BEGIN
    IF TG_TABLE_NAME = 'opening_balance_batches' THEN
        IF OLD.is_locked AND COALESCE(current_setting('hooyah.posting_context', true), '') <> '1' THEN
            RAISE EXCEPTION 'Locked opening balance batch (%) cannot be modified or deleted.', OLD.cutoff_date;
        END IF;
        RETURN COALESCE(NEW, OLD);
    END IF;

    v_batch_id := COALESCE(NEW.batch_id, OLD.batch_id);
    SELECT is_locked INTO v_locked FROM public.opening_balance_batches WHERE id = v_batch_id;
    IF COALESCE(v_locked, false) THEN
        RAISE EXCEPTION 'Opening balance lines are locked after owner approval.';
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_post_balanced_journal(p_idempotency_key text, p_entry_date date, p_reference_type text, p_reference_id uuid, p_description text, p_debit_account text, p_credit_account text, p_amount_inr numeric, p_party_type text DEFAULT NULL::text, p_party_id uuid DEFAULT NULL::uuid, p_memo text DEFAULT ''::text)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_entry_id UUID;
    v_amt NUMERIC(14,2);
BEGIN
    v_amt := round(COALESCE(p_amount_inr, 0), 2);
    IF v_amt <= 0 THEN
        RETURN;
    END IF;

    INSERT INTO public.journal_entries (
        idempotency_key, entry_date, reference_type, reference_id, description
    ) VALUES (
        p_idempotency_key, p_entry_date, p_reference_type, p_reference_id, p_description
    )
    ON CONFLICT (idempotency_key) DO NOTHING
    RETURNING id INTO v_entry_id;

    IF v_entry_id IS NULL THEN
        RETURN;
    END IF;

    INSERT INTO public.journal_lines (
        journal_entry_id, line_no, account_code, debit_inr, credit_inr, party_type, party_id, memo
    ) VALUES
        (v_entry_id, 1, p_debit_account, v_amt, 0, p_party_type, p_party_id, COALESCE(p_memo, p_description)),
        (v_entry_id, 2, p_credit_account, 0, v_amt, p_party_type, p_party_id, COALESCE(p_memo, p_description));
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_prevent_ledger_mutation()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    RAISE EXCEPTION 'Table % is an append-only audit ledger; % operations are prohibited.', TG_TABLE_NAME, TG_OP;
END;
$function$;

CREATE OR REPLACE FUNCTION public.fn_verify_journal_balanced()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_entry_id UUID;
    v_dr NUMERIC(14,2);
    v_cr NUMERIC(14,2);
    v_cnt INTEGER;
BEGIN
    IF TG_TABLE_NAME = 'journal_entries' THEN
        v_entry_id := NEW.id;
    ELSIF TG_OP = 'DELETE' THEN
        v_entry_id := OLD.journal_entry_id;
    ELSE
        v_entry_id := NEW.journal_entry_id;
    END IF;

    IF v_entry_id IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT
        COALESCE(SUM(debit_inr), 0),
        COALESCE(SUM(credit_inr), 0),
        COUNT(*)
    INTO v_dr, v_cr, v_cnt
    FROM public.journal_lines
    WHERE journal_entry_id = v_entry_id;

    IF v_cnt < 2 OR v_dr <= 0 OR v_dr <> v_cr THEN
        RAISE EXCEPTION
        'Unbalanced journal entry % (lines=%, debits=%, credits=%)',
        v_entry_id, v_cnt, v_dr, v_cr;
    END IF;

    RETURN NULL;
END;
$function$;

CREATE OR REPLACE FUNCTION public.has_any_role(VARIADIC allowed_roles app_role[])
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
    SELECT COALESCE(public.current_app_role() = ANY(allowed_roles), false);
$function$;

CREATE OR REPLACE FUNCTION public.is_active_staff()
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
    SELECT EXISTS (
        SELECT 1
          FROM public.user_profiles
         WHERE id = auth.uid()
           AND is_active = true
    );
$function$;

CREATE OR REPLACE FUNCTION public.rpc_approve_attendance_correction(p_attendance_id uuid, p_approve boolean, p_approve_overtime boolean DEFAULT true)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_rec public.attendance_records%ROWTYPE;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can approve attendance corrections and overtime.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;

    SELECT * INTO v_rec FROM public.attendance_records WHERE id = p_attendance_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Attendance record not found.'; END IF;

    IF p_approve THEN
        UPDATE public.attendance_records
           SET status = COALESCE(requested_status, status),
               overtime_hours = COALESCE(requested_overtime_hours, overtime_hours),
               overtime_approved = CASE WHEN COALESCE(requested_overtime_hours, overtime_hours) > 0 THEN p_approve_overtime ELSE false END,
               is_correction = false,
               correction_approved = true,
               approved_by_owner_id = auth.uid(),
               approved_by_owner_name = v_staff
         WHERE id = p_attendance_id;
    ELSE
        UPDATE public.attendance_records
           SET is_correction = false,
               correction_approved = false,
               requested_status = NULL,
               requested_overtime_hours = NULL,
               approved_by_owner_id = auth.uid(),
               approved_by_owner_name = v_staff || ' (Rejected)'
         WHERE id = p_attendance_id;
    END IF;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_approve_opening_balances(p_batch_id uuid)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_batch public.opening_balance_batches%ROWTYPE;
    v_dr NUMERIC(14,2);
    v_cr NUMERIC(14,2);
    v_line public.opening_balance_lines%ROWTYPE;
    v_sup_id UUID;
    v_cust_id UUID;
    v_fg_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can approve and lock Opening Balances.';
        END IF;
    ELSE
        RAISE EXCEPTION 'Authenticated OWNER required.';
    END IF;

    SELECT * INTO v_batch FROM public.opening_balance_batches WHERE id = p_batch_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Opening balance batch not found.'; END IF;
    IF v_batch.is_locked THEN RAISE EXCEPTION 'Duplicate approval blocked: batch already locked.'; END IF;

    SELECT COALESCE(SUM(debit_inr), 0), COALESCE(SUM(credit_inr), 0)
      INTO v_dr, v_cr
      FROM public.opening_balance_lines
     WHERE batch_id = p_batch_id;

    IF v_dr <= 0 OR v_dr <> v_cr THEN
        RAISE EXCEPTION 'Opening Trial Balance unbalanced: Debits % vs Credits %.', v_dr, v_cr;
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    FOR v_line IN SELECT * FROM public.opening_balance_lines WHERE batch_id = p_batch_id LOOP
        IF v_line.category = 'RM' THEN
            INSERT INTO public.raw_materials (code, name, standard_rate_inr, latest_purchase_price_inr)
            VALUES (upper(trim(v_line.code_or_name)), COALESCE(NULLIF(v_line.notes, ''), v_line.code_or_name), v_line.unit_wac_inr, v_line.unit_wac_inr)
            ON CONFLICT (code) DO NOTHING;

            IF v_line.quantity > 0 THEN
                INSERT INTO public.raw_material_transactions (
                    idempotency_key, material_code, tx_type, quantity_kg, rate_inr, total_amount_inr,
                    recorded_by_role, recorded_by_name, notes, tx_timestamp
                ) VALUES (
                    'ob-rm-' || v_line.id::text, upper(trim(v_line.code_or_name)), 'OPENING',
                    v_line.quantity, v_line.unit_wac_inr, v_line.debit_inr,
                    'OWNER', v_staff, 'Opening 2026-11-30: ' || v_line.notes, v_batch.cutoff_date::timestamptz
                ) ON CONFLICT (idempotency_key) DO NOTHING;
            END IF;
        ELSIF v_line.category = 'FG' THEN
            SELECT id INTO v_fg_id FROM public.finished_products WHERE sku = upper(trim(v_line.code_or_name));
            IF NOT FOUND THEN
                INSERT INTO public.finished_products (sku, name, selling_price_per_pair_inr, standard_cost_per_pair_inr)
                VALUES (upper(trim(v_line.code_or_name)), COALESCE(NULLIF(v_line.notes, ''), v_line.code_or_name), GREATEST(round(v_line.unit_wac_inr * 1.4, 2), 1), v_line.unit_wac_inr)
                RETURNING id INTO v_fg_id;
            END IF;
            IF v_line.quantity > 0 THEN
                INSERT INTO public.finished_goods_transactions (
                    idempotency_key, product_id, tx_type, quantity_pairs, unit_cost_inr, recorded_by_name, notes, tx_timestamp
                ) VALUES (
                    'ob-fg-' || v_line.id::text, v_fg_id, 'OPENING', v_line.quantity::integer, v_line.unit_wac_inr,
                    v_staff, 'Opening 2026-11-30: ' || v_line.notes, v_batch.cutoff_date::timestamptz
                ) ON CONFLICT (idempotency_key) DO NOTHING;
            END IF;
        ELSIF v_line.category IN ('SUPPLIER_PAYABLE', 'SUPPLIER_ADVANCE') THEN
            INSERT INTO public.suppliers (name) VALUES (trim(v_line.code_or_name)) ON CONFLICT (name) DO NOTHING;
            SELECT id INTO v_sup_id FROM public.suppliers WHERE name = trim(v_line.code_or_name);
            IF v_line.category = 'SUPPLIER_PAYABLE' AND v_line.credit_inr > 0 THEN
                UPDATE public.suppliers SET opening_balance_payable_inr = opening_balance_payable_inr + v_line.credit_inr WHERE id = v_sup_id;
                PERFORM public.fn_post_balanced_journal('ob-ap-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_AP', v_sup_id, 'Opening payable ' || v_line.code_or_name, '3000', '2000', v_line.credit_inr, 'SUPPLIER', v_sup_id, v_line.notes);
            ELSIF v_line.category = 'SUPPLIER_ADVANCE' AND v_line.debit_inr > 0 THEN
                UPDATE public.suppliers SET opening_advance_inr = opening_advance_inr + v_line.debit_inr WHERE id = v_sup_id;
                PERFORM public.fn_post_balanced_journal('ob-sadv-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_SUP_ADV', v_sup_id, 'Opening supplier adv ' || v_line.code_or_name, '1410', '3000', v_line.debit_inr, 'SUPPLIER', v_sup_id, v_line.notes);
            END IF;
        ELSIF v_line.category IN ('CUSTOMER_RECEIVABLE', 'CUSTOMER_ADVANCE') THEN
            INSERT INTO public.customers (name) VALUES (trim(v_line.code_or_name)) ON CONFLICT (name) DO NOTHING;
            SELECT id INTO v_cust_id FROM public.customers WHERE name = trim(v_line.code_or_name);
            IF v_line.category = 'CUSTOMER_RECEIVABLE' AND v_line.debit_inr > 0 THEN
                UPDATE public.customers SET opening_balance_receivable_inr = opening_balance_receivable_inr + v_line.debit_inr WHERE id = v_cust_id;
                PERFORM public.fn_post_balanced_journal('ob-ar-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_AR', v_cust_id, 'Opening receivable ' || v_line.code_or_name, '1100', '3000', v_line.debit_inr, 'CUSTOMER', v_cust_id, v_line.notes);
            ELSIF v_line.category = 'CUSTOMER_ADVANCE' AND v_line.credit_inr > 0 THEN
                UPDATE public.customers SET opening_advance_inr = opening_advance_inr + v_line.credit_inr WHERE id = v_cust_id;
                PERFORM public.fn_post_balanced_journal('ob-cadv-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_CUST_ADV', v_cust_id, 'Opening customer adv ' || v_line.code_or_name, '3000', '2200', v_line.credit_inr, 'CUSTOMER', v_cust_id, v_line.notes);
            END IF;
        ELSIF v_line.category = 'BANK' AND v_line.debit_inr > 0 THEN
            INSERT INTO public.financial_transactions (idempotency_key, tx_type, account, amount_inr, party_name, reference_no, notes, tx_timestamp)
            VALUES ('ob-bnk-' || v_line.id::text, 'OPENING_BANK', 'BANK', v_line.debit_inr, v_line.code_or_name, 'OB-2026-11-30', v_line.notes, v_batch.cutoff_date::timestamptz)
            ON CONFLICT (idempotency_key) DO NOTHING;
        ELSIF v_line.category = 'CASH' AND v_line.debit_inr > 0 THEN
            INSERT INTO public.financial_transactions (idempotency_key, tx_type, account, amount_inr, party_name, reference_no, notes, tx_timestamp)
            VALUES ('ob-csh-' || v_line.id::text, 'OPENING_CASH', 'CASH', v_line.debit_inr, v_line.code_or_name, 'OB-2026-11-30', v_line.notes, v_batch.cutoff_date::timestamptz)
            ON CONFLICT (idempotency_key) DO NOTHING;
        ELSIF v_line.category = 'OTHER_ASSET' AND v_line.code_or_name = 'GST Recoverable' AND v_line.debit_inr > 0 THEN
            PERFORM public.fn_post_balanced_journal('ob-gst-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_GST', v_line.id, 'Opening GST recoverable', '1400', '3000', v_line.debit_inr, NULL, NULL, v_line.notes);
        ELSIF v_line.category = 'CAPITAL' AND v_line.credit_inr > 0 THEN
            IF v_line.code_or_name NOT IN ('Ajith Capital', 'Shajahan Capital', 'Demo Equity Adjustment') THEN RAISE EXCEPTION 'Unmapped capital: %', v_line.code_or_name; END IF;
            PERFORM public.fn_post_balanced_journal('ob-cap-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_CAPITAL', v_line.id, 'Opening capital: ' || v_line.code_or_name, '3000',
                CASE v_line.code_or_name WHEN 'Ajith Capital' THEN '3001' WHEN 'Shajahan Capital' THEN '3002' WHEN 'Demo Equity Adjustment' THEN '3003' END,
                v_line.credit_inr, NULL, NULL, v_line.notes);
        ELSIF v_line.category = 'OTHER_ASSET' AND v_line.debit_inr > 0 THEN
            INSERT INTO public.financial_transactions (idempotency_key, tx_type, account, amount_inr, party_name, reference_no, notes, tx_timestamp)
            VALUES ('ob-ast-' || v_line.id::text, 'OPENING_OTHER_ASSET', 'BANK', v_line.debit_inr, v_line.code_or_name, 'OB-2026-11-30', v_line.notes, v_batch.cutoff_date::timestamptz)
            ON CONFLICT (idempotency_key) DO NOTHING;
        ELSIF v_line.category = 'OTHER_LIABILITY' AND v_line.credit_inr > 0 THEN
            INSERT INTO public.financial_transactions (idempotency_key, tx_type, account, amount_inr, party_name, reference_no, notes, tx_timestamp)
            VALUES ('ob-lib-' || v_line.id::text, 'OPENING_OTHER_LIABILITY', 'BANK', v_line.credit_inr, v_line.code_or_name, 'OB-2026-11-30', v_line.notes, v_batch.cutoff_date::timestamptz)
            ON CONFLICT (idempotency_key) DO NOTHING;
        ELSIF v_line.category = 'OWNER_CURRENT' AND v_line.credit_inr > 0 THEN
            PERFORM public.fn_post_balanced_journal('ob-own-' || v_line.id::text, v_batch.cutoff_date, 'OPENING_OWNER_CUR', v_line.id, 'Opening Owner Current: ' || v_line.code_or_name, '3000', '3010', v_line.credit_inr, NULL, NULL, v_line.notes);
        END IF;
    END LOOP;

    UPDATE public.opening_balance_batches
       SET is_locked = true,
           approved_by_user_id = auth.uid(),
           approved_by_name = v_staff,
           approved_at = now()
     WHERE id = p_batch_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_approve_payroll_month(p_payroll_month text)
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_cnt INTEGER;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can approve monthly payroll.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;

    UPDATE public.payroll_runs
       SET status = 'APPROVED',
           approved_by_owner_name = v_staff,
           approved_at = now()
     WHERE payroll_month = p_payroll_month AND status = 'DRAFT';

    GET DIAGNOSTICS v_cnt = ROW_COUNT;
    IF v_cnt = 0 THEN RAISE EXCEPTION 'No draft payroll runs found to approve for %.', p_payroll_month; END IF;
    RETURN v_cnt;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_close_costing_month(p_costing_month text)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_policy public.costing_policies%ROWTYPE;
    v_m_start TIMESTAMPTZ;
    v_m_end TIMESTAMPTZ;
    v_actual_lab NUMERIC(14,2);
    v_indirect_sal NUMERIC(14,2);
    v_actual_oh NUMERIC(14,2);
    v_actual_fixed_oh NUMERIC(14,2);
    v_excluded_fin NUMERIC(14,2);
    v_excluded_total NUMERIC(14,2);
    v_good_pairs INTEGER;
    v_absorbed_lab NUMERIC(14,2);
    v_absorbed_oh NUMERIC(14,2);
    v_mat_var NUMERIC(14,2) := 0;
    v_open_wip NUMERIC(14,2) := 0;
    v_idle_loss NUMERIC(14,2);
    v_lab_var NUMERIC(14,2);
    v_oh_var NUMERIC(14,2);
    v_batch RECORD;
    v_net_batch_rm NUMERIC(14,2);
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can run Month-End Costing Close.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;
    IF p_costing_month !~ '^\d{4}-\d{2}$' THEN RAISE EXCEPTION 'Month must be YYYY-MM.'; END IF;
    IF EXISTS (SELECT 1 FROM public.month_end_costing_closes WHERE costing_month = p_costing_month) THEN
        RAISE EXCEPTION 'Duplicate month-end close blocked for %.', p_costing_month;
    END IF;

    SELECT * INTO v_policy FROM public.costing_policies WHERE id = 1;
    v_m_start := (p_costing_month || '-01')::date::timestamptz;
    v_m_end := (date_trunc('month', (p_costing_month || '-01')::date) + interval '1 month')::timestamptz;

    SELECT
        COALESCE(SUM(gross_earned_inr) FILTER (WHERE is_production_direct = true), 0),
        COALESCE(SUM(gross_earned_inr) FILTER (WHERE is_production_direct = false), 0)
      INTO v_actual_lab, v_indirect_sal
      FROM public.payroll_runs
     WHERE payroll_month = p_costing_month AND status IN ('POSTED', 'PAID');

    SELECT
        COALESCE(SUM(amount_inr) FILTER (WHERE expense_category <> 'ADMIN_AND_SELLING'), 0),
        COALESCE(SUM(amount_inr) FILTER (WHERE expense_category IN ('FACTORY_RENT', 'OTHER_PRODUCTION_OH', 'MACHINERY_DEPRECIATION')), 0),
        COALESCE(SUM(amount_inr) FILTER (WHERE expense_category = 'ADMIN_AND_SELLING'), 0)
      INTO v_actual_oh, v_actual_fixed_oh, v_excluded_fin
      FROM public.financial_transactions
     WHERE tx_type IN ('FACTORY_EXPENSE', 'MACHINERY_DEPRECIATION')
       AND tx_timestamp >= v_m_start AND tx_timestamp < v_m_end;

    v_excluded_total := round(v_indirect_sal + v_excluded_fin, 2);

    SELECT
        COALESCE(SUM(good_pairs_produced), 0),
        COALESCE(SUM(absorbed_labour_inr), 0),
        COALESCE(SUM(absorbed_overhead_inr), 0)
      INTO v_good_pairs, v_absorbed_lab, v_absorbed_oh
      FROM public.production_batches
     WHERE status = 'COMPLETED'
       AND (completion_date IS NULL OR to_char(completion_date, 'YYYY-MM') <= p_costing_month);

    FOR v_batch IN
        SELECT * FROM public.production_batches
         WHERE status = 'COMPLETED'
           AND (completion_date IS NULL OR to_char(completion_date, 'YYYY-MM') <= p_costing_month)
         FOR UPDATE
    LOOP
        SELECT GREATEST(
            COALESCE(SUM(total_amount_inr) FILTER (WHERE tx_type = 'ISSUE'), 0)
            - COALESCE(SUM(total_amount_inr) FILTER (WHERE tx_type = 'RETURN'), 0),
            0
        ) INTO v_net_batch_rm
        FROM public.raw_material_transactions
        WHERE production_batch_id = v_batch.id;

        IF v_net_batch_rm > 0 THEN
            v_mat_var := v_mat_var + round(v_net_batch_rm - v_batch.standard_rm_cost_for_good_pairs_inr, 2);
        END IF;

        UPDATE public.production_batches SET status = 'CLOSED_RECONCILED' WHERE id = v_batch.id;
    END LOOP;

    SELECT COALESCE(SUM(GREATEST(
        COALESCE((SELECT SUM(total_amount_inr) FROM public.raw_material_transactions t WHERE t.production_batch_id = b.id AND t.tx_type = 'ISSUE'), 0)
        - COALESCE((SELECT SUM(total_amount_inr) FROM public.raw_material_transactions t WHERE t.production_batch_id = b.id AND t.tx_type = 'RETURN'), 0),
        0
    )), 0) INTO v_open_wip
    FROM public.production_batches b WHERE b.status = 'OPEN';

    v_idle_loss := CASE
        WHEN v_good_pairs < GREATEST(v_policy.normal_capacity_pairs_per_month, 1) AND v_actual_fixed_oh > 0
        THEN round(v_actual_fixed_oh * ((v_policy.normal_capacity_pairs_per_month - v_good_pairs)::numeric / v_policy.normal_capacity_pairs_per_month::numeric), 2)
        ELSE 0
    END;

    v_lab_var := round(v_actual_lab - v_absorbed_lab, 2);
    v_oh_var := round(v_actual_oh - v_absorbed_oh - v_idle_loss, 2);

    INSERT INTO public.month_end_costing_closes (
        costing_month, is_closed, total_good_pairs, normal_capacity_pairs,
        actual_direct_labour_inr, absorbed_direct_labour_inr, actual_eligible_overhead_inr,
        absorbed_overhead_inr, idle_capacity_loss_inr, material_usage_variance_inr,
        labour_variance_inr, overhead_variance_inr, abnormal_production_loss_inr,
        excluded_admin_and_selling_inr, closing_wip_value_inr, closed_by_owner_name, closed_by_user_id
    ) VALUES (
        p_costing_month, true, v_good_pairs, v_policy.normal_capacity_pairs_per_month,
        v_actual_lab, v_absorbed_lab, v_actual_oh,
        v_absorbed_oh, v_idle_loss, v_mat_var,
        v_lab_var, v_oh_var, v_idle_loss,
        v_excluded_total, v_open_wip, v_staff, auth.uid()
    );

    -- Post clearing & variance journals so 5290/5490 clear against 5200/5100 without double counting
    IF v_absorbed_lab > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-lab-abs-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Month-end labour absorption ' || p_costing_month, '5290', '5200', v_absorbed_lab, NULL, NULL, p_costing_month);
    END IF;
    IF v_lab_var > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-lab-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Direct labour variance ' || p_costing_month, '5520', '5200', v_lab_var, NULL, NULL, p_costing_month);
    ELSIF v_lab_var < 0 THEN
        PERFORM public.fn_post_balanced_journal('me-lab-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Favourable labour variance ' || p_costing_month, '5200', '5520', -v_lab_var, NULL, NULL, p_costing_month);
    END IF;

    IF v_absorbed_oh > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-oh-abs-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Month-end overhead absorption ' || p_costing_month, '5490', '5100', v_absorbed_oh, NULL, NULL, p_costing_month);
    END IF;
    IF v_idle_loss > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-idle-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Idle capacity loss ' || p_costing_month, '5540', '5100', v_idle_loss, NULL, NULL, p_costing_month);
    END IF;
    IF v_oh_var > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-oh-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Overhead variance ' || p_costing_month, '5530', '5100', v_oh_var, NULL, NULL, p_costing_month);
    ELSIF v_oh_var < 0 THEN
        PERFORM public.fn_post_balanced_journal('me-oh-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Favourable overhead variance ' || p_costing_month, '5100', '5530', -v_oh_var, NULL, NULL, p_costing_month);
    END IF;

    IF v_mat_var > 0 THEN
        PERFORM public.fn_post_balanced_journal('me-mat-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Material usage variance ' || p_costing_month, '5510', '1300', v_mat_var, NULL, NULL, p_costing_month);
    ELSIF v_mat_var < 0 THEN
        PERFORM public.fn_post_balanced_journal('me-mat-var-' || p_costing_month, CURRENT_DATE, 'MONTH_END_CLOSE', NULL, 'Favourable material variance ' || p_costing_month, '1300', '5510', -v_mat_var, NULL, NULL, p_costing_month);
    END IF;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_complete_production_batch(p_batch_id uuid, p_good_pairs integer, p_rejected_pairs integer DEFAULT 0, p_actual_machine_hours numeric DEFAULT 0, p_completion_date date DEFAULT CURRENT_DATE, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_batch public.production_batches%ROWTYPE;
    v_fg public.finished_products%ROWTYPE;
    v_policy public.costing_policies%ROWTYPE;
    v_bom_id UUID;
    v_std_rm_kg_pair NUMERIC(14,6) := 0;
    v_std_rm_cost_pair NUMERIC(14,6) := 0;
    v_pack_pair NUMERIC(14,6) := 0;
    v_line RECORD;
    v_mult NUMERIC(10,6);
    v_wac NUMERIC(14,4);
    v_fixed_oh_pair NUMERIC(14,6);
    v_oh_pair NUMERIC(14,6);
    v_std_rm_total NUMERIC(14,2);
    v_lab_total NUMERIC(14,2);
    v_oh_total NUMERIC(14,2);
    v_transfer_total NUMERIC(14,2);
    v_transfer_unit NUMERIC(14,4);
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('TECHNICIAN', 'SALES_DISPATCH', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role to complete production batch.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;
    IF p_good_pairs <= 0 THEN RAISE EXCEPTION 'Good pairs produced must be > 0.'; END IF;

    SELECT * INTO v_batch FROM public.production_batches WHERE id = p_batch_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Production batch not found.'; END IF;
    IF v_batch.fg_transferred OR v_batch.status <> 'OPEN' THEN
        RAISE EXCEPTION 'Duplicate batch completion blocked: % is already %.', v_batch.batch_number, v_batch.status;
    END IF;

    SELECT * INTO v_fg FROM public.finished_products WHERE id = v_batch.product_id;
    SELECT * INTO v_policy FROM public.costing_policies WHERE id = 1;
    v_bom_id := COALESCE(v_batch.bom_id, (SELECT id FROM public.bom_headers WHERE product_id = v_fg.id AND is_active = true LIMIT 1));

    IF v_bom_id IS NOT NULL THEN
        FOR v_line IN SELECT * FROM public.bom_lines WHERE bom_id = v_bom_id LOOP
            v_mult := CASE v_line.uom WHEN 'GRAM' THEN 0.001 ELSE 1.0 END;
            IF v_line.item_type = 'RAW_MATERIAL' THEN
                SELECT COALESCE(NULLIF(current_wac_inr, 0), standard_rate_inr, v_line.manual_unit_rate_inr)
                  INTO v_wac FROM public.raw_materials WHERE code = v_line.material_code;
                v_std_rm_kg_pair := v_std_rm_kg_pair + (v_line.standard_qty_per_pair * v_mult * (1.0 + v_line.normal_wastage_percent / 100.0));
                v_std_rm_cost_pair := v_std_rm_cost_pair + (v_line.standard_qty_per_pair * v_mult * (1.0 + v_line.normal_wastage_percent / 100.0) * COALESCE(v_wac, v_line.manual_unit_rate_inr));
            ELSE
                v_pack_pair := v_pack_pair + (v_line.standard_qty_per_pair * (1.0 + v_line.normal_wastage_percent / 100.0) * v_line.manual_unit_rate_inr);
            END IF;
        END LOOP;
    END IF;

    IF v_std_rm_cost_pair = 0 THEN
        v_std_rm_cost_pair := round(COALESCE(NULLIF(v_fg.current_wac_inr, 0), v_fg.standard_cost_per_pair_inr) * 0.55, 4);
    END IF;
    IF v_pack_pair = 0 THEN v_pack_pair := v_policy.default_packing_per_pair_inr; END IF;

    v_fixed_oh_pair := (v_policy.default_factory_rent_monthly_inr + v_policy.default_depreciation_monthly_inr + v_policy.default_other_prod_overhead_monthly_inr)
                       / GREATEST(v_policy.normal_capacity_pairs_per_month, 1);
    v_oh_pair := v_pack_pair + v_policy.default_electricity_per_pair_inr + v_fixed_oh_pair;

    v_std_rm_total := round(v_std_rm_cost_pair * p_good_pairs, 2);
    v_lab_total := round(v_policy.default_standard_labour_per_pair_inr * p_good_pairs, 2);
    v_oh_total := round(v_oh_pair * p_good_pairs, 2);
    v_transfer_total := round(v_std_rm_total + v_lab_total + v_oh_total, 2);
    v_transfer_unit := round(v_transfer_total / p_good_pairs, 4);

    UPDATE public.production_batches
       SET good_pairs_produced = p_good_pairs,
           rejected_pairs = GREATEST(p_rejected_pairs, 0),
           actual_machine_hours = GREATEST(p_actual_machine_hours, 0),
           completion_date = p_completion_date,
           status = 'COMPLETED',
           fg_transferred = true,
           transferred_cost_inr = v_transfer_total,
           standard_rm_required_kg = round(v_std_rm_kg_pair * p_good_pairs, 3),
           standard_rm_cost_for_good_pairs_inr = v_std_rm_total,
           absorbed_labour_inr = v_lab_total,
           absorbed_overhead_inr = v_oh_total,
           notes = COALESCE(NULLIF(trim(p_notes), ''), notes)
     WHERE id = v_batch.id;

    INSERT INTO public.finished_goods_transactions (
        idempotency_key, product_id, tx_type, quantity_pairs, unit_cost_inr, cogs_amount_inr,
        production_batch_id, recorded_by_name, recorded_by_user_id, notes, tx_timestamp
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), 'batch-fg-' || v_batch.id::text),
        v_fg.id, 'PRODUCTION_ADD', p_good_pairs, v_transfer_unit, v_transfer_total,
        v_batch.id, v_staff, auth.uid(),
        'Batch ' || v_batch.batch_number || ' (' || p_good_pairs || ' good, ' || GREATEST(p_rejected_pairs, 0) || ' rejected)',
        p_completion_date::timestamptz
    ) RETURNING id INTO v_tx_id;

    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_create_production_batch(p_batch_number text, p_customer_order_ref text, p_product_id uuid, p_bom_id uuid DEFAULT NULL::uuid, p_machine_number text DEFAULT 'Machine 1'::text, p_target_pairs integer DEFAULT 100, p_notes text DEFAULT ''::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_bom UUID;
    v_batch_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('TECHNICIAN', 'SALES_DISPATCH', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role to create production batch.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;
    IF p_target_pairs <= 0 THEN RAISE EXCEPTION 'Target pairs must be > 0.'; END IF;

    v_bom := COALESCE(p_bom_id, (SELECT id FROM public.bom_headers WHERE product_id = p_product_id AND is_active = true LIMIT 1));

    INSERT INTO public.production_batches (
        batch_number, customer_order_ref, product_id, bom_id, machine_number, target_pairs,
        status, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        upper(trim(p_batch_number)), COALESCE(p_customer_order_ref, ''), p_product_id, v_bom,
        COALESCE(NULLIF(trim(p_machine_number), ''), 'Machine 1'), p_target_pairs,
        'OPEN', v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_batch_id;
    RETURN v_batch_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_issue_raw_material(p_material_code text, p_machine_number text, p_quantity_kg numeric, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text, p_production_batch_id uuid DEFAULT NULL::uuid)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_tx_id UUID;
    v_batch public.production_batches%ROWTYPE;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('TECHNICIAN', 'PURCHASE_STOREKEEPER', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for material issue.';
        END IF;
    ELSE
        v_role := 'TECHNICIAN'; v_staff := 'SQL Test';
    END IF;

    IF p_production_batch_id IS NOT NULL THEN
        SELECT * INTO v_batch FROM public.production_batches WHERE id = p_production_batch_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'Production batch not found.'; END IF;
        IF v_batch.status <> 'OPEN' THEN
            RAISE EXCEPTION 'Cannot issue material to closed/completed batch %.', v_batch.batch_number;
        END IF;
    END IF;

    INSERT INTO public.raw_material_transactions (
        idempotency_key, material_code, tx_type, quantity_kg, machine_number,
        production_batch_id, recorded_by_role, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        upper(trim(p_material_code)), 'ISSUE', p_quantity_kg, trim(p_machine_number),
        p_production_batch_id, v_role, v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_post_payroll_to_gl(p_payroll_month text)
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_run public.payroll_runs%ROWTYPE;
    v_emp public.employees%ROWTYPE;
    v_wage_acc TEXT;
    v_stat_total NUMERIC(12,2);
    v_cnt INTEGER := 0;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can post payroll to General Ledger.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    FOR v_run IN SELECT * FROM public.payroll_runs WHERE payroll_month = p_payroll_month AND status = 'APPROVED' FOR UPDATE LOOP
        SELECT * INTO v_emp FROM public.employees WHERE id = v_run.employee_id FOR UPDATE;
        v_wage_acc := CASE WHEN v_run.is_production_direct THEN '5200' ELSE '5300' END;

        IF v_run.net_pay_inr > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'pay-net-' || v_run.id::text, CURRENT_DATE, 'PAYROLL_ACCRUAL', v_run.id,
                'Payroll ' || p_payroll_month || ' (' || v_emp.employee_code || ' Net)',
                v_wage_acc, '2400', v_run.net_pay_inr, 'EMPLOYEE', v_emp.id, v_emp.name
            );
        END IF;
        IF v_run.advance_recovered_inr > 0 THEN
            UPDATE public.employees
               SET total_advance_recovered_inr = total_advance_recovered_inr + v_run.advance_recovered_inr,
                   updated_at = now()
             WHERE id = v_emp.id;
            PERFORM public.fn_post_balanced_journal(
                'pay-adv-' || v_run.id::text, CURRENT_DATE, 'PAYROLL_ADV_RECOV', v_run.id,
                'Payroll ' || p_payroll_month || ' (' || v_emp.employee_code || ' Adv Recov)',
                v_wage_acc, '1420', v_run.advance_recovered_inr, 'EMPLOYEE', v_emp.id, v_emp.name
            );
        END IF;
        v_stat_total := round(v_run.pf_deduction_inr + v_run.esi_deduction_inr + v_run.professional_tax_inr + v_run.other_deductions_inr, 2);
        IF v_stat_total > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'pay-stat-' || v_run.id::text, CURRENT_DATE, 'PAYROLL_STATUTORY', v_run.id,
                'Payroll ' || p_payroll_month || ' (' || v_emp.employee_code || ' Statutory)',
                v_wage_acc, '2410', v_stat_total, 'EMPLOYEE', v_emp.id, v_emp.name
            );
        END IF;

        UPDATE public.payroll_runs
           SET status = 'POSTED',
               posted_at = now()
         WHERE id = v_run.id;
        v_cnt := v_cnt + 1;
    END LOOP;

    IF v_cnt = 0 THEN RAISE EXCEPTION 'No approved payroll runs found to post for %.', p_payroll_month; END IF;
    RETURN v_cnt;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_post_purchase_invoice(p_payload jsonb)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_supplier public.suppliers%ROWTYPE;
    v_inv_id UUID;
    v_doc_type document_type;
    v_status invoice_status;
    v_inv_no TEXT;
    v_is_interstate BOOLEAN;
    v_is_recoverable BOOLEAN;
    v_freight NUMERIC(14,2);
    v_other_landed NUMERIC(14,2);
    v_header_disc NUMERIC(14,2);
    v_adv_adj NUMERIC(14,2);
    v_pay_mode payment_mode;
    v_freight_acc money_account;
    v_idem TEXT;
    v_ts TIMESTAMPTZ;
    v_line JSONB;
    v_line_no SMALLINT := 0;
    v_gross_sum NUMERIC(14,2) := 0;
    v_subtotal_taxable NUMERIC(14,2) := 0;
    v_cgst_sum NUMERIC(14,2) := 0;
    v_sgst_sum NUMERIC(14,2) := 0;
    v_igst_sum NUMERIC(14,2) := 0;
    v_stock_total NUMERIC(14,2) := 0;
    v_grand_total NUMERIC(14,2) := 0;
    v_supplier_bill_total NUMERIC(14,2) := 0;
    v_net_payable NUMERIC(14,2) := 0;
    v_freight_total NUMERIC(14,2) := 0;
    v_rm_code TEXT;
    v_qty NUMERIC(12,3);
    v_rate NUMERIC(12,2);
    v_disc NUMERIC(14,2);
    v_gst_rate NUMERIC(5,2);
    v_line_gross NUMERIC(14,2);
    v_share_hdr_disc NUMERIC(14,2);
    v_taxable NUMERIC(14,2);
    v_gst_amt NUMERIC(14,2);
    v_cgst NUMERIC(14,2);
    v_sgst NUMERIC(14,2);
    v_igst NUMERIC(14,2);
    v_alloc_freight NUMERIC(14,2);
    v_landed_total NUMERIC(14,2);
    v_landed_unit NUMERIC(14,4);
    v_acc money_account;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('PURCHASE_STOREKEEPER', 'OWNER') THEN
            RAISE EXCEPTION 'Role % is not authorized to post purchase invoices.', COALESCE(v_role::text, 'INACTIVE_OR_NONE');
        END IF;
    ELSE
        RAISE EXCEPTION 'Authenticated user required.'
            USING ERRCODE = '42501';
    END IF;

    v_idem := COALESCE(NULLIF(p_payload->>'idempotency_key', ''), gen_random_uuid()::text);
    SELECT id INTO v_inv_id FROM public.purchase_invoices WHERE idempotency_key = v_idem;
    IF FOUND THEN RETURN v_inv_id; END IF;

    v_doc_type := COALESCE((p_payload->>'document_type')::document_type, 'TAX_INVOICE');
    v_status := CASE WHEN v_doc_type IN ('PROFORMA', 'QUOTATION') THEN 'DRAFT'::invoice_status ELSE 'CONFIRMED'::invoice_status END;
    v_inv_no := trim(p_payload->>'invoice_number');
    v_is_interstate := COALESCE((p_payload->>'is_interstate')::boolean, false);
    v_is_recoverable := COALESCE((p_payload->>'is_gst_recoverable')::boolean, true);
    v_freight := round(COALESCE((p_payload->>'inward_freight_inr')::numeric, 0), 2);
    v_other_landed := round(COALESCE((p_payload->>'other_landed_cost_inr')::numeric, 0), 2);
    v_header_disc := round(COALESCE((p_payload->>'header_discount_inr')::numeric, 0), 2);
    v_adv_adj := round(COALESCE((p_payload->>'advance_adjusted_inr')::numeric, 0), 2);
    v_pay_mode := COALESCE((p_payload->>'payment_mode')::payment_mode, 'CREDIT');
    v_freight_acc := NULLIF(p_payload->>'freight_payment_account', '')::money_account;
    v_ts := COALESCE((p_payload->>'invoice_timestamp')::timestamptz, now());
    v_freight_total := v_freight + v_other_landed;

    IF v_inv_no IS NULL OR length(v_inv_no) = 0 THEN
        RAISE EXCEPTION 'Supplier invoice number is required.';
    END IF;
    IF jsonb_array_length(COALESCE(p_payload->'lines', '[]'::jsonb)) = 0 THEN
        RAISE EXCEPTION 'At least one purchase line item is required.';
    END IF;

    SELECT * INTO v_supplier FROM public.suppliers WHERE id = (p_payload->>'supplier_id')::uuid FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Supplier not found.'; END IF;

    IF v_adv_adj > v_supplier.advance_balance_inr THEN
        RAISE EXCEPTION 'Advance adjustment INR % exceeds available supplier advance INR %.', v_adv_adj, v_supplier.advance_balance_inr;
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    INSERT INTO public.purchase_invoices (
        idempotency_key, supplier_id, invoice_number, document_type, status,
        is_interstate, is_gst_recoverable, inward_freight_inr, other_landed_cost_inr,
        freight_payment_account, header_discount_inr, advance_adjusted_inr,
        payment_mode, invoice_image_path, notes, recorded_by_user_id, recorded_by_role,
        recorded_by_name, invoice_timestamp
    ) VALUES (
        v_idem, v_supplier.id, v_inv_no, v_doc_type, v_status,
        v_is_interstate, v_is_recoverable, v_freight, v_other_landed,
        v_freight_acc, v_header_disc, v_adv_adj,
        v_pay_mode, p_payload->>'invoice_image_path', COALESCE(p_payload->>'notes', ''),
        auth.uid(), v_role, v_staff, v_ts
    ) RETURNING id INTO v_inv_id;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p_payload->'lines') LOOP
        v_qty := (v_line->>'quantity_kg')::numeric;
        v_rate := (v_line->>'unit_price_inr')::numeric;
        v_disc := COALESCE((v_line->>'discount_inr')::numeric, 0);
        IF v_qty <= 0 OR v_rate <= 0 THEN RAISE EXCEPTION 'Line qty and rate must be > 0.'; END IF;
        v_gross_sum := v_gross_sum + GREATEST(round(v_qty * v_rate - v_disc, 2), 0);
    END LOOP;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p_payload->'lines') LOOP
        v_line_no := v_line_no + 1;
        v_rm_code := upper(trim(v_line->>'material_code'));
        v_qty := (v_line->>'quantity_kg')::numeric;
        v_rate := (v_line->>'unit_price_inr')::numeric;
        v_disc := round(COALESCE((v_line->>'discount_inr')::numeric, 0), 2);
        v_gst_rate := (v_line->>'gst_rate_percent')::numeric;

        IF NOT EXISTS (SELECT 1 FROM public.gst_tax_rates WHERE rate_percent = v_gst_rate AND is_active = true) THEN
            RAISE EXCEPTION 'Unverified GST rate %.', v_gst_rate;
        END IF;

        v_line_gross := GREATEST(round(v_qty * v_rate - v_disc, 2), 0);
        v_share_hdr_disc := CASE WHEN v_gross_sum > 0 THEN round((v_line_gross / v_gross_sum) * v_header_disc, 2) ELSE 0 END;
        v_taxable := GREATEST(v_line_gross - v_share_hdr_disc, 0);

        IF v_doc_type = 'TAX_INVOICE' THEN
            v_gst_amt := round(v_taxable * (v_gst_rate / 100.0), 2);
            IF v_is_interstate THEN
                v_igst := v_gst_amt; v_cgst := 0; v_sgst := 0;
            ELSE
                v_igst := 0;
                v_cgst := round(v_gst_amt / 2.0, 2);
                v_sgst := v_gst_amt - v_cgst;
            END IF;
        ELSE
            v_gst_amt := 0; v_cgst := 0; v_sgst := 0; v_igst := 0;
        END IF;

        v_alloc_freight := CASE WHEN v_gross_sum > 0 THEN round((v_line_gross / v_gross_sum) * v_freight_total, 2) ELSE 0 END;
        v_landed_total := v_taxable + v_alloc_freight + CASE WHEN v_doc_type = 'TAX_INVOICE' AND NOT v_is_recoverable THEN v_gst_amt ELSE 0 END;
        v_landed_unit := round(v_landed_total / v_qty, 4);

        INSERT INTO public.purchase_invoice_lines (
            invoice_id, line_no, material_code, quantity_kg, unit_price_inr, discount_inr,
            taxable_value_inr, gst_rate_percent, cgst_inr, sgst_inr, igst_inr,
            allocated_freight_inr, landed_cost_total_inr, landed_unit_cost_inr
        ) VALUES (
            v_inv_id, v_line_no, v_rm_code, v_qty, v_rate, v_disc,
            v_taxable, v_gst_rate, v_cgst, v_sgst, v_igst,
            v_alloc_freight, v_landed_total, v_landed_unit
        );

        v_subtotal_taxable := v_subtotal_taxable + v_taxable;
        v_cgst_sum := v_cgst_sum + v_cgst;
        v_sgst_sum := v_sgst_sum + v_sgst;
        v_igst_sum := v_igst_sum + v_igst;
        v_stock_total := v_stock_total + v_landed_total;

        IF v_status = 'CONFIRMED' THEN
            UPDATE public.raw_materials
               SET latest_purchase_price_inr = round(v_taxable / v_qty, 2)
             WHERE code = v_rm_code;

            INSERT INTO public.raw_material_transactions (
                idempotency_key, material_code, tx_type, quantity_kg, rate_inr, total_amount_inr,
                supplier_id, purchase_invoice_id, invoice_number, invoice_image_path,
                payment_mode, recorded_by_role, recorded_by_name, recorded_by_user_id, notes, tx_timestamp
            ) VALUES (
                v_idem || '-line-' || v_line_no::text, v_rm_code, 'PURCHASE_RECEIPT', v_qty, v_landed_unit, v_landed_total,
                v_supplier.id, v_inv_id, v_inv_no, p_payload->>'invoice_image_path',
                v_pay_mode, v_role, v_staff, auth.uid(), COALESCE(p_payload->>'notes', 'Bill ' || v_inv_no), v_ts
            );
        END IF;
    END LOOP;

    v_grand_total := v_subtotal_taxable + v_cgst_sum + v_sgst_sum + v_igst_sum + v_freight_total;
    v_supplier_bill_total := v_grand_total - CASE WHEN v_freight_acc IS NOT NULL THEN v_freight_total ELSE 0 END;

    UPDATE public.purchase_invoices
       SET subtotal_taxable_inr = v_subtotal_taxable,
           cgst_total_inr = v_cgst_sum,
           sgst_total_inr = v_sgst_sum,
           igst_total_inr = v_igst_sum,
           grand_total_inr = v_grand_total
     WHERE id = v_inv_id;

    IF v_status = 'CONFIRMED' THEN
        UPDATE public.suppliers
           SET total_purchased_inr = total_purchased_inr + v_supplier_bill_total,
               total_advance_adjusted_inr = total_advance_adjusted_inr + v_adv_adj
         WHERE id = v_supplier.id;

        PERFORM public.fn_post_balanced_journal(
            'pur-stk-' || v_inv_id::text, v_ts::date, 'PURCHASE_INVOICE', v_inv_id,
            'Purchase ' || v_inv_no || ' (' || v_supplier.name || ')',
            '1200', '2000', v_stock_total - CASE WHEN v_freight_acc IS NOT NULL THEN v_freight_total ELSE 0 END,
            'SUPPLIER', v_supplier.id, v_inv_no
        );

        IF v_freight_acc IS NOT NULL AND v_freight_total > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'pur-frt-' || v_inv_id::text, v_ts::date, 'PURCHASE_FREIGHT', v_inv_id,
                'Inward freight ' || v_inv_no,
                '1200',
                CASE v_freight_acc WHEN 'BANK' THEN '1010' WHEN 'CASH' THEN '1000' ELSE '3010' END,
                v_freight_total, NULL, NULL, 'Paid separately'
            );
        END IF;

        IF v_is_recoverable AND (v_cgst_sum + v_sgst_sum + v_igst_sum) > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'pur-gst-' || v_inv_id::text, v_ts::date, 'INPUT_GST', v_inv_id,
                'Input GST ' || v_inv_no,
                '1400', '2000', v_cgst_sum + v_sgst_sum + v_igst_sum,
                'SUPPLIER', v_supplier.id, v_inv_no
            );
        END IF;

        IF v_adv_adj > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'pur-adv-' || v_inv_id::text, v_ts::date, 'SUPPLIER_ADV_ADJ', v_inv_id,
                'Supplier advance adjusted ' || v_inv_no,
                '2000', '1410', v_adv_adj, 'SUPPLIER', v_supplier.id, v_inv_no
            );
        END IF;

        v_net_payable := GREATEST(v_supplier_bill_total - v_adv_adj, 0);
        IF v_pay_mode <> 'CREDIT' AND v_net_payable > 0 THEN
            v_acc := CASE v_pay_mode WHEN 'PAID_BANK' THEN 'BANK'::money_account WHEN 'PAID_CASH' THEN 'CASH'::money_account ELSE 'OWNER_PERSONAL'::money_account END;
            INSERT INTO public.financial_transactions (
                idempotency_key, tx_type, account, amount_inr, supplier_id, party_name, reference_no, notes, tx_timestamp
            ) VALUES (
                'fin-pur-' || v_inv_id::text, 'SUPPLIER_PAYMENT', v_acc, v_net_payable, v_supplier.id, v_supplier.name, v_inv_no, 'Invoice settlement', v_ts
            ) ON CONFLICT (idempotency_key) DO NOTHING;
        END IF;
    END IF;

    RETURN v_inv_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_post_sales_invoice(p_payload jsonb)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_customer public.customers%ROWTYPE;
    v_inv_id UUID;
    v_doc_type document_type;
    v_status invoice_status;
    v_inv_no TEXT;
    v_is_interstate BOOLEAN;
    v_header_disc NUMERIC(14,2);
    v_adv_adj NUMERIC(14,2);
    v_pay_mode payment_mode;
    v_idem TEXT;
    v_ts TIMESTAMPTZ;
    v_line JSONB;
    v_line_no SMALLINT := 0;
    v_gross_sum NUMERIC(14,2) := 0;
    v_subtotal_taxable NUMERIC(14,2) := 0;
    v_cgst_sum NUMERIC(14,2) := 0;
    v_sgst_sum NUMERIC(14,2) := 0;
    v_igst_sum NUMERIC(14,2) := 0;
    v_grand_total NUMERIC(14,2) := 0;
    v_cogs_sum NUMERIC(14,2) := 0;
    v_net_receivable NUMERIC(14,2) := 0;
    v_prod_id UUID;
    v_fg public.finished_products%ROWTYPE;
    v_qty INTEGER;
    v_rate NUMERIC(12,2);
    v_disc NUMERIC(14,2);
    v_gst_rate NUMERIC(5,2);
    v_line_gross NUMERIC(14,2);
    v_share_hdr_disc NUMERIC(14,2);
    v_taxable NUMERIC(14,2);
    v_gst_amt NUMERIC(14,2);
    v_cgst NUMERIC(14,2);
    v_sgst NUMERIC(14,2);
    v_igst NUMERIC(14,2);
    v_line_total NUMERIC(14,2);
    v_line_cogs NUMERIC(14,2);
    v_tx_rec public.finished_goods_transactions%ROWTYPE;
    v_acc money_account;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('SALES_DISPATCH', 'OWNER') THEN
            RAISE EXCEPTION 'Role % is not authorized to post sales invoices.', COALESCE(v_role::text, 'INACTIVE_OR_NONE');
        END IF;
    ELSE
        v_role := COALESCE((p_payload->>'recorded_by_role')::app_role, 'OWNER');
        v_staff := COALESCE(p_payload->>'recorded_by_name', 'SQL Seed');
    END IF;

    v_idem := COALESCE(NULLIF(p_payload->>'idempotency_key', ''), gen_random_uuid()::text);
    SELECT id INTO v_inv_id FROM public.sales_invoices WHERE idempotency_key = v_idem;
    IF FOUND THEN RETURN v_inv_id; END IF;

    v_doc_type := COALESCE((p_payload->>'document_type')::document_type, 'TAX_INVOICE');
    v_status := CASE WHEN v_doc_type IN ('PROFORMA', 'QUOTATION') THEN 'DRAFT'::invoice_status ELSE 'CONFIRMED'::invoice_status END;
    v_inv_no := trim(p_payload->>'invoice_number');
    v_is_interstate := COALESCE((p_payload->>'is_interstate')::boolean, false);
    v_header_disc := round(COALESCE((p_payload->>'header_discount_inr')::numeric, 0), 2);
    v_adv_adj := round(COALESCE((p_payload->>'advance_adjusted_inr')::numeric, 0), 2);
    v_pay_mode := COALESCE((p_payload->>'payment_mode')::payment_mode, 'PAID_BANK');
    v_ts := COALESCE((p_payload->>'invoice_timestamp')::timestamptz, now());

    IF v_pay_mode = 'OWNER_PERSONAL' THEN RAISE EXCEPTION 'Sales cannot use OWNER_PERSONAL.'; END IF;
    IF v_inv_no IS NULL OR length(v_inv_no) = 0 THEN RAISE EXCEPTION 'Sales invoice number is required.'; END IF;

    SELECT * INTO v_customer FROM public.customers WHERE id = (p_payload->>'customer_id')::uuid FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Customer not found.'; END IF;

    IF v_adv_adj > v_customer.advance_balance_inr THEN
        RAISE EXCEPTION 'Advance adjustment INR % exceeds customer advance INR %.', v_adv_adj, v_customer.advance_balance_inr;
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    INSERT INTO public.sales_invoices (
        idempotency_key, customer_id, invoice_number, document_type, status, is_interstate,
        header_discount_inr, advance_adjusted_inr, payment_mode, notes,
        recorded_by_user_id, recorded_by_role, recorded_by_name, invoice_timestamp
    ) VALUES (
        v_idem, v_customer.id, v_inv_no, v_doc_type, v_status, v_is_interstate,
        v_header_disc, v_adv_adj, v_pay_mode, COALESCE(p_payload->>'notes', ''),
        auth.uid(), v_role, v_staff, v_ts
    ) RETURNING id INTO v_inv_id;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p_payload->'lines') LOOP
        v_qty := (v_line->>'quantity_pairs')::integer;
        v_rate := (v_line->>'unit_price_inr')::numeric;
        v_disc := COALESCE((v_line->>'discount_inr')::numeric, 0);
        IF v_qty <= 0 OR v_rate <= 0 THEN RAISE EXCEPTION 'Pairs and price must be > 0.'; END IF;
        v_gross_sum := v_gross_sum + GREATEST(round(v_qty * v_rate - v_disc, 2), 0);
    END LOOP;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p_payload->'lines') LOOP
        v_line_no := v_line_no + 1;
        v_prod_id := (v_line->>'product_id')::uuid;
        v_qty := (v_line->>'quantity_pairs')::integer;
        v_rate := (v_line->>'unit_price_inr')::numeric;
        v_disc := round(COALESCE((v_line->>'discount_inr')::numeric, 0), 2);
        v_gst_rate := (v_line->>'gst_rate_percent')::numeric;

        IF NOT EXISTS (SELECT 1 FROM public.gst_tax_rates WHERE rate_percent = v_gst_rate AND is_active = true) THEN
            RAISE EXCEPTION 'Unverified GST rate %.', v_gst_rate;
        END IF;

        SELECT * INTO v_fg FROM public.finished_products WHERE id = v_prod_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'Finished product % not found.', v_prod_id; END IF;

        v_line_gross := GREATEST(round(v_qty * v_rate - v_disc, 2), 0);
        v_share_hdr_disc := CASE WHEN v_gross_sum > 0 THEN round((v_line_gross / v_gross_sum) * v_header_disc, 2) ELSE 0 END;
        v_taxable := GREATEST(v_line_gross - v_share_hdr_disc, 0);
        IF v_doc_type = 'TAX_INVOICE' THEN
            v_gst_amt := round(v_taxable * (v_gst_rate / 100.0), 2);
            IF v_is_interstate THEN v_igst := v_gst_amt; v_cgst := 0; v_sgst := 0;
            ELSE v_igst := 0; v_cgst := round(v_gst_amt / 2.0, 2); v_sgst := v_gst_amt - v_cgst;
            END IF;
        ELSE
            v_gst_amt := 0; v_cgst := 0; v_sgst := 0; v_igst := 0;
        END IF;
        v_line_total := v_taxable + v_gst_amt;

        v_line_cogs := 0;
        IF v_status = 'CONFIRMED' THEN
            INSERT INTO public.finished_goods_transactions (
                idempotency_key, product_id, tx_type, quantity_pairs, unit_price_inr, total_amount_inr,
                customer_id, sales_invoice_id, invoice_number, payment_mode, recorded_by_name, recorded_by_user_id, notes, tx_timestamp
            ) VALUES (
                v_idem || '-fg-' || v_line_no::text, v_prod_id, 'SALE_DISPATCH', v_qty, v_rate, v_line_total,
                v_customer.id, v_inv_id, v_inv_no, v_pay_mode, v_staff, auth.uid(), v_inv_no, v_ts
            ) RETURNING * INTO v_tx_rec;
            v_line_cogs := v_tx_rec.cogs_amount_inr;
        END IF;

        INSERT INTO public.sales_invoice_lines (
            invoice_id, line_no, product_id, quantity_pairs, unit_price_inr, discount_inr,
            taxable_value_inr, gst_rate_percent, cgst_inr, sgst_inr, igst_inr,
            line_total_inr, unit_cogs_wac_inr, cogs_total_inr
        ) VALUES (
            v_inv_id, v_line_no, v_prod_id, v_qty, v_rate, v_disc,
            v_taxable, v_gst_rate, v_cgst, v_sgst, v_igst,
            v_line_total, COALESCE(v_tx_rec.unit_cost_inr, v_fg.current_wac_inr), v_line_cogs
        );

        v_subtotal_taxable := v_subtotal_taxable + v_taxable;
        v_cgst_sum := v_cgst_sum + v_cgst;
        v_sgst_sum := v_sgst_sum + v_sgst;
        v_igst_sum := v_igst_sum + v_igst;
        v_grand_total := v_grand_total + v_line_total;
        v_cogs_sum := v_cogs_sum + v_line_cogs;
    END LOOP;

    UPDATE public.sales_invoices
       SET subtotal_taxable_inr = v_subtotal_taxable,
           cgst_total_inr = v_cgst_sum,
           sgst_total_inr = v_sgst_sum,
           igst_total_inr = v_igst_sum,
           grand_total_inr = v_grand_total,
           total_cogs_inr = v_cogs_sum
     WHERE id = v_inv_id;

    IF v_status = 'CONFIRMED' THEN
        UPDATE public.customers
           SET total_sales_inr = total_sales_inr + v_grand_total,
               total_advance_adjusted_inr = total_advance_adjusted_inr + v_adv_adj
         WHERE id = v_customer.id;

        PERFORM public.fn_post_balanced_journal(
            'sale-rev-' || v_inv_id::text, v_ts::date, 'SALES_INVOICE', v_inv_id,
            'Sales Revenue ' || v_inv_no, '1100', '4000', v_subtotal_taxable, 'CUSTOMER', v_customer.id, v_inv_no
        );
        IF (v_cgst_sum + v_sgst_sum + v_igst_sum) > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'sale-gst-' || v_inv_id::text, v_ts::date, 'OUTPUT_GST', v_inv_id,
                'Output GST ' || v_inv_no, '1100', '2100', v_cgst_sum + v_sgst_sum + v_igst_sum, 'CUSTOMER', v_customer.id, v_inv_no
            );
        END IF;
        IF v_cogs_sum > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'sale-cogs-' || v_inv_id::text, v_ts::date, 'SALES_COGS', v_inv_id,
                'COGS ' || v_inv_no, '5000', '1210', v_cogs_sum, NULL, NULL, 'Moving WAC'
            );
        END IF;
        IF v_adv_adj > 0 THEN
            PERFORM public.fn_post_balanced_journal(
                'sale-adv-' || v_inv_id::text, v_ts::date, 'CUSTOMER_ADV_ADJ', v_inv_id,
                'Customer advance adjusted ' || v_inv_no, '2200', '1100', v_adv_adj, 'CUSTOMER', v_customer.id, v_inv_no
            );
        END IF;

        v_net_receivable := GREATEST(v_grand_total - v_adv_adj, 0);
        IF v_pay_mode IN ('PAID_BANK', 'PAID_CASH') AND v_net_receivable > 0 THEN
            v_acc := CASE v_pay_mode WHEN 'PAID_BANK' THEN 'BANK'::money_account ELSE 'CASH'::money_account END;
            INSERT INTO public.financial_transactions (
                idempotency_key, tx_type, account, amount_inr, customer_id, party_name, reference_no, notes, tx_timestamp
            ) VALUES (
                'fin-sale-' || v_inv_id::text, 'CUSTOMER_RECEIPT', v_acc, v_net_receivable, v_customer.id, v_customer.name, v_inv_no, 'Immediate collection', v_ts
            ) ON CONFLICT (idempotency_key) DO NOTHING;
        END IF;
    END IF;

    RETURN v_inv_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_attendance(p_employee_id uuid, p_attendance_date date, p_status attendance_status, p_overtime_hours numeric DEFAULT 0, p_overtime_approved boolean DEFAULT false, p_notes text DEFAULT ''::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_emp public.employees%ROWTYPE;
    v_month TEXT;
    v_rec_id UUID;
    v_ot_approved BOOLEAN;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('OWNER', 'PURCHASE_STOREKEEPER', 'SALES_DISPATCH') THEN
            RAISE EXCEPTION 'Unauthorized role for attendance entry.';
        END IF;
    ELSE
        v_role := 'OWNER'; v_staff := 'Mr. Ajith Sha AS';
    END IF;

    IF p_overtime_hours < 0 OR p_overtime_hours > 24 THEN
        RAISE EXCEPTION 'Overtime hours must be between 0 and 24.';
    END IF;

    SELECT * INTO v_emp FROM public.employees WHERE id = p_employee_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Employee not found.'; END IF;
    IF v_emp.employment_status = 'INACTIVE' THEN
        RAISE EXCEPTION 'Cannot mark attendance for inactive employee %.', v_emp.employee_code;
    END IF;

    v_month := to_char(p_attendance_date, 'YYYY-MM');
    IF EXISTS (SELECT 1 FROM public.payroll_runs WHERE payroll_month = v_month AND status IN ('POSTED', 'PAID')) THEN
        RAISE EXCEPTION 'Payroll for % is already posted/paid; request owner correction.', v_month;
    END IF;

    -- Only OWNER can pre-approve overtime on initial entry
    v_ot_approved := CASE WHEN v_role = 'OWNER' THEN p_overtime_approved ELSE false END;

    INSERT INTO public.attendance_records (
        employee_id, attendance_date, payroll_month, status, overtime_hours, overtime_approved,
        recorded_by_role, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        p_employee_id, p_attendance_date, v_month, p_status, round(p_overtime_hours, 2), v_ot_approved,
        v_role, v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_rec_id;

    RETURN v_rec_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_customer_advance(p_customer_id uuid, p_amount_inr numeric, p_account money_account, p_reference_no text DEFAULT ''::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_cust public.customers%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('SALES_DISPATCH', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for customer advance.';
        END IF;
    END IF;
    IF p_account = 'OWNER_PERSONAL' THEN RAISE EXCEPTION 'Customer advances cannot enter Owner Personal account.'; END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Advance amount must be > 0.'; END IF;
    SELECT * INTO v_cust FROM public.customers WHERE id = p_customer_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Customer not found.'; END IF;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, customer_id, party_name, reference_no, notes, recorded_by_user_id
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        'CUSTOMER_ADVANCE', p_account, round(p_amount_inr, 2), v_cust.id, v_cust.name,
        COALESCE(NULLIF(trim(p_reference_no), ''), 'CUST-ADV'), COALESCE(p_notes, ''), auth.uid()
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_customer_collection(p_customer_id uuid, p_amount_inr numeric, p_account money_account, p_reference_no text DEFAULT ''::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_cust public.customers%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('SALES_DISPATCH', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for customer collection.';
        END IF;
    END IF;
    IF p_account = 'OWNER_PERSONAL' THEN RAISE EXCEPTION 'Customer receipts cannot enter Owner Personal account.'; END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Collection amount must be > 0.'; END IF;
    SELECT * INTO v_cust FROM public.customers WHERE id = p_customer_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Customer not found.'; END IF;
    IF p_amount_inr > v_cust.balance_receivable_inr + 0.01 THEN
        RAISE EXCEPTION 'Collection exceeds customer receivable balance (INR %).', v_cust.balance_receivable_inr;
    END IF;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, customer_id, party_name, reference_no, notes, recorded_by_user_id
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        'CUSTOMER_RECEIPT', p_account, round(p_amount_inr, 2), v_cust.id, v_cust.name,
        COALESCE(NULLIF(trim(p_reference_no), ''), 'CUST-RCPT'), COALESCE(p_notes, ''), auth.uid()
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_factory_expense(p_amount_inr numeric, p_account money_account, p_title text, p_notes text DEFAULT ''::text, p_expense_category expense_category DEFAULT 'GENERAL_PROD_OVERHEAD'::expense_category, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_tx_type financial_tx_type;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can record factory/admin expenses.';
        END IF;
    END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Expense amount must be > 0.'; END IF;
    IF trim(COALESCE(p_title, '')) = '' THEN RAISE EXCEPTION 'Expense title is required.'; END IF;

    v_tx_type := CASE WHEN p_expense_category = 'MACHINERY_DEPRECIATION' THEN 'MACHINERY_DEPRECIATION'::financial_tx_type ELSE 'FACTORY_EXPENSE'::financial_tx_type END;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, expense_category, party_name, reference_no, notes, recorded_by_user_id
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        v_tx_type, p_account, round(p_amount_inr, 2), p_expense_category, trim(p_title), 'EXP', COALESCE(p_notes, ''), auth.uid()
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_fg_production(p_product_id uuid, p_quantity_pairs integer, p_unit_cost_inr numeric DEFAULT NULL::numeric, p_notes text DEFAULT ''::text, p_production_batch_id uuid DEFAULT NULL::uuid, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('SALES_DISPATCH', 'TECHNICIAN', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for finished goods entry.';
        END IF;
    ELSE
        v_staff := 'SQL Staff';
    END IF;
    IF p_quantity_pairs <= 0 THEN RAISE EXCEPTION 'Production pairs must be > 0.'; END IF;

    INSERT INTO public.finished_goods_transactions (
        idempotency_key, product_id, tx_type, quantity_pairs, unit_cost_inr,
        production_batch_id, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        p_product_id, 'PRODUCTION_ADD', p_quantity_pairs, COALESCE(p_unit_cost_inr, 0),
        p_production_batch_id, v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_salary_advance(p_employee_id uuid, p_amount_inr numeric, p_account money_account, p_advance_date date DEFAULT CURRENT_DATE, p_reference_no text DEFAULT ''::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_emp public.employees%ROWTYPE;
    v_adv_id UUID;
    v_idem TEXT;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can record salary advances.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Salary advance must be > 0.'; END IF;

    SELECT * INTO v_emp FROM public.employees WHERE id = p_employee_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Employee not found.'; END IF;

    v_idem := COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text);
    SELECT id INTO v_adv_id FROM public.salary_advances WHERE idempotency_key = v_idem;
    IF FOUND THEN RETURN v_adv_id; END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    INSERT INTO public.salary_advances (
        idempotency_key, employee_id, advance_date, account, amount_inr, reference_no, notes, recorded_by_name, recorded_by_user_id
    ) VALUES (
        v_idem, v_emp.id, p_advance_date, p_account, round(p_amount_inr, 2),
        COALESCE(NULLIF(trim(p_reference_no), ''), 'SAL-ADV'), COALESCE(p_notes, ''), v_staff, auth.uid()
    ) RETURNING id INTO v_adv_id;

    UPDATE public.employees
       SET total_advance_paid_inr = total_advance_paid_inr + round(p_amount_inr, 2),
           updated_at = now()
     WHERE id = v_emp.id;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, employee_id, party_name, reference_no, notes, recorded_by_user_id, tx_timestamp
    ) VALUES (
        'fin-sadv-' || v_adv_id::text, 'SALARY_ADVANCE', p_account, round(p_amount_inr, 2),
        v_emp.id, v_emp.employee_code || ' - ' || v_emp.name,
        COALESCE(NULLIF(trim(p_reference_no), ''), 'SAL-ADV'), COALESCE(p_notes, ''), auth.uid(), p_advance_date::timestamptz
    ) ON CONFLICT (idempotency_key) DO NOTHING;

    RETURN v_adv_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_salary_payment(p_payroll_run_id uuid, p_amount_inr numeric, p_account money_account, p_payment_date date DEFAULT CURRENT_DATE, p_utr_number text DEFAULT ''::text, p_receipt_image_path text DEFAULT NULL::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_run public.payroll_runs%ROWTYPE;
    v_emp public.employees%ROWTYPE;
    v_pay_id UUID;
    v_rem NUMERIC(12,2);
    v_new_paid NUMERIC(12,2);
    v_utr TEXT;
    v_idem TEXT;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can confirm salary bank/cash payments.';
        END IF;
    ELSE
        v_staff := 'Mr. Ajith Sha AS';
    END IF;

    v_utr := trim(COALESCE(p_utr_number, ''));
    IF v_utr = '' THEN RAISE EXCEPTION 'UTR / payment reference number is required.'; END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Salary payment amount must be > 0.'; END IF;

    v_idem := COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text);
    SELECT id INTO v_pay_id FROM public.salary_payments WHERE idempotency_key = v_idem;
    IF FOUND THEN RETURN v_pay_id; END IF;

    SELECT * INTO v_run FROM public.payroll_runs WHERE id = p_payroll_run_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Payroll run not found.'; END IF;
    IF v_run.status NOT IN ('POSTED', 'PAID') THEN
        RAISE EXCEPTION 'Payroll run must be POSTED to GL before payment.';
    END IF;

    v_rem := GREATEST(v_run.net_pay_inr - v_run.paid_amount_inr, 0);
    IF p_amount_inr > v_rem + 0.01 THEN
        RAISE EXCEPTION 'Salary overpayment blocked: remaining payable is INR %.', v_rem;
    END IF;

    SELECT * INTO v_emp FROM public.employees WHERE id = v_run.employee_id;

    INSERT INTO public.salary_payments (
        idempotency_key, payroll_run_id, employee_id, payroll_month, payment_date,
        account, amount_inr, utr_number, receipt_image_path, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        v_idem, v_run.id, v_emp.id, v_run.payroll_month, p_payment_date,
        p_account, round(p_amount_inr, 2), v_utr, p_receipt_image_path, v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_pay_id;

    v_new_paid := round(v_run.paid_amount_inr + p_amount_inr, 2);
    UPDATE public.payroll_runs
       SET paid_amount_inr = v_new_paid,
           status = CASE WHEN v_new_paid + 0.01 >= net_pay_inr THEN 'PAID'::payroll_status ELSE status END
     WHERE id = v_run.id;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, employee_id, party_name, reference_no, notes, recorded_by_user_id, tx_timestamp
    ) VALUES (
        'fin-spay-' || v_pay_id::text, 'SALARY_PAYMENT', p_account, round(p_amount_inr, 2),
        v_emp.id, v_emp.employee_code || ' - ' || v_emp.name, v_utr, COALESCE(p_notes, 'Salary payment'), auth.uid(), p_payment_date::timestamptz
    ) ON CONFLICT (idempotency_key) DO NOTHING;

    RETURN v_pay_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_supplier_advance(p_supplier_id uuid, p_amount_inr numeric, p_account money_account, p_reference_no text DEFAULT ''::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_sup public.suppliers%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('PURCHASE_STOREKEEPER', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for supplier advance.';
        END IF;
    END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Advance amount must be > 0.'; END IF;
    SELECT * INTO v_sup FROM public.suppliers WHERE id = p_supplier_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Supplier not found.'; END IF;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, supplier_id, party_name, reference_no, notes, recorded_by_user_id
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        'SUPPLIER_ADVANCE', p_account, round(p_amount_inr, 2), v_sup.id, v_sup.name,
        COALESCE(NULLIF(trim(p_reference_no), ''), 'SUP-ADV'), COALESCE(p_notes, ''), auth.uid()
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_record_supplier_payment(p_supplier_id uuid, p_amount_inr numeric, p_account money_account, p_reference_no text DEFAULT ''::text, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_sup public.suppliers%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('PURCHASE_STOREKEEPER', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for supplier payment.';
        END IF;
    END IF;
    IF p_amount_inr <= 0 THEN RAISE EXCEPTION 'Payment amount must be > 0.'; END IF;
    SELECT * INTO v_sup FROM public.suppliers WHERE id = p_supplier_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Supplier not found.'; END IF;
    IF p_amount_inr > v_sup.balance_payable_inr + 0.01 THEN
        RAISE EXCEPTION 'Payment exceeds supplier payable balance (INR %).', v_sup.balance_payable_inr;
    END IF;

    INSERT INTO public.financial_transactions (
        idempotency_key, tx_type, account, amount_inr, supplier_id, party_name, reference_no, notes, recorded_by_user_id
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        'SUPPLIER_PAYMENT', p_account, round(p_amount_inr, 2), v_sup.id, v_sup.name,
        COALESCE(NULLIF(trim(p_reference_no), ''), 'SUP-PAY'), COALESCE(p_notes, ''), auth.uid()
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_request_attendance_correction(p_attendance_id uuid, p_requested_status attendance_status, p_requested_overtime_hours numeric, p_reason text)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('OWNER', 'PURCHASE_STOREKEEPER', 'SALES_DISPATCH') THEN
            RAISE EXCEPTION 'Unauthorized role for attendance correction request.';
        END IF;
    ELSE
        v_staff := 'Coordinator';
    END IF;

    IF trim(COALESCE(p_reason, '')) = '' THEN RAISE EXCEPTION 'Correction reason is required.'; END IF;

    UPDATE public.attendance_records
       SET is_correction = true,
           correction_approved = false,
           requested_status = p_requested_status,
           requested_overtime_hours = round(GREATEST(p_requested_overtime_hours, 0), 2),
           correction_reason = trim(p_reason),
           notes = notes || ' | Correction requested by ' || v_staff || ': ' || trim(p_reason)
     WHERE id = p_attendance_id;

    IF NOT FOUND THEN RAISE EXCEPTION 'Attendance record not found.'; END IF;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_return_raw_material(p_original_issue_tx_id uuid, p_quantity_kg numeric, p_notes text DEFAULT ''::text, p_idempotency_key text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_staff TEXT;
    v_issue public.raw_material_transactions%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role, full_name INTO v_role, v_staff FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('TECHNICIAN', 'PURCHASE_STOREKEEPER', 'OWNER') THEN
            RAISE EXCEPTION 'Unauthorized role for material return.';
        END IF;
    ELSE
        v_role := 'TECHNICIAN'; v_staff := 'SQL Test';
    END IF;

    SELECT * INTO v_issue FROM public.raw_material_transactions WHERE id = p_original_issue_tx_id AND tx_type = 'ISSUE';
    IF NOT FOUND THEN RAISE EXCEPTION 'Original issue transaction not found.'; END IF;

    INSERT INTO public.raw_material_transactions (
        idempotency_key, material_code, tx_type, quantity_kg, machine_number,
        original_issue_tx_id, production_batch_id, recorded_by_role, recorded_by_name, recorded_by_user_id, notes
    ) VALUES (
        COALESCE(NULLIF(p_idempotency_key, ''), gen_random_uuid()::text),
        v_issue.material_code, 'RETURN', p_quantity_kg, v_issue.machine_number,
        p_original_issue_tx_id, v_issue.production_batch_id, v_role, v_staff, auth.uid(), COALESCE(p_notes, '')
    ) RETURNING id INTO v_tx_id;
    RETURN v_tx_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_run_monthly_payroll(p_payroll_month text)
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_policy public.costing_policies%ROWTYPE;
    v_month_start DATE;
    v_month_end DATE;
    v_cal_days NUMERIC(6,2);
    v_emp public.employees%ROWTYPE;
    v_present NUMERIC(6,2);
    v_half NUMERIC(6,2);
    v_paid_leave NUMERIC(6,2);
    v_unpaid_leave NUMERIC(6,2);
    v_weekly_hol NUMERIC(6,2);
    v_public_hol NUMERIC(6,2);
    v_ot_hours NUMERIC(7,2);
    v_sched_days INTEGER;
    v_divisor NUMERIC(6,2);
    v_unpaid_days NUMERIC(6,2);
    v_abs_ded NUMERIC(12,2);
    v_ot_pay NUMERIC(12,2);
    v_gross NUMERIC(12,2);
    v_pf NUMERIC(12,2);
    v_esi NUMERIC(12,2);
    v_pt NUMERIC(12,2);
    v_other NUMERIC(12,2);
    v_before_adv NUMERIC(12,2);
    v_adv_recov NUMERIC(12,2);
    v_net NUMERIC(12,2);
    v_count INTEGER := 0;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can run monthly payroll.';
        END IF;
    END IF;
    IF p_payroll_month !~ '^\d{4}-\d{2}$' THEN RAISE EXCEPTION 'Month must be YYYY-MM.'; END IF;

    SELECT * INTO v_policy FROM public.costing_policies WHERE id = 1;
    v_month_start := to_date(p_payroll_month || '-01', 'YYYY-MM-DD');
    v_month_end := (date_trunc('month', v_month_start) + interval '1 month - 1 day')::date;
    v_cal_days := EXTRACT(DAY FROM v_month_end);

    FOR v_emp IN SELECT * FROM public.employees WHERE employment_status <> 'INACTIVE' ORDER BY employee_code LOOP
        IF EXISTS (SELECT 1 FROM public.payroll_runs WHERE employee_id = v_emp.id AND payroll_month = p_payroll_month AND status IN ('POSTED', 'PAID')) THEN
            CONTINUE;
        END IF;

        SELECT
            COALESCE(COUNT(*) FILTER (WHERE status = 'PRESENT'), 0),
            COALESCE(COUNT(*) FILTER (WHERE status = 'HALF_DAY'), 0),
            COALESCE(COUNT(*) FILTER (WHERE status = 'PAID_LEAVE'), 0),
            COALESCE(COUNT(*) FILTER (WHERE status = 'UNPAID_LEAVE'), 0),
            COALESCE(COUNT(*) FILTER (WHERE status = 'WEEKLY_HOLIDAY'), 0),
            COALESCE(COUNT(*) FILTER (WHERE status = 'PUBLIC_HOLIDAY'), 0),
            COALESCE(SUM(overtime_hours) FILTER (WHERE overtime_approved = true), 0)
        INTO v_present, v_half, v_paid_leave, v_unpaid_leave, v_weekly_hol, v_public_hol, v_ot_hours
        FROM public.attendance_records
        WHERE employee_id = v_emp.id AND payroll_month = p_payroll_month;

        SELECT COUNT(*) INTO v_sched_days
        FROM generate_series(v_month_start, v_month_end, interval '1 day') d
        WHERE (v_emp.working_calendar = 'MON_FRI' AND EXTRACT(ISODOW FROM d) <= 5)
           OR (v_emp.working_calendar <> 'MON_FRI' AND EXTRACT(ISODOW FROM d) <= 6);

        v_divisor := CASE v_emp.salary_divisor_policy
            WHEN 'CALENDAR_DAYS_IN_MONTH' THEN v_cal_days
            WHEN 'SCHEDULED_WORKING_DAYS' THEN GREATEST(v_sched_days, 1)
            ELSE GREATEST(v_emp.configured_divisor_days, 1)
        END;

        -- Paid Leave, Weekly Holiday & Public Holiday cause ZERO salary deduction!
        v_unpaid_days := v_unpaid_leave + (v_half * 0.5);
        v_abs_ded := LEAST(round((v_emp.monthly_salary_inr / v_divisor) * v_unpaid_days, 2), v_emp.monthly_salary_inr);
        v_ot_pay := round(((v_emp.monthly_salary_inr / v_divisor) / GREATEST(v_policy.standard_daily_hours, 1)) * v_policy.overtime_multiplier * v_ot_hours, 2);
        v_gross := GREATEST(round(v_emp.monthly_salary_inr - v_abs_ded + v_ot_pay, 2), 0);

        v_pf := CASE WHEN v_emp.pf_applicable THEN round(v_emp.basic_salary_inr * (v_emp.pf_employee_percent / 100.0), 2) ELSE 0 END;
        v_esi := CASE WHEN v_emp.esi_applicable THEN round(v_gross * (v_emp.esi_employee_percent / 100.0), 2) ELSE 0 END;
        v_pt := v_emp.professional_tax_inr;
        v_other := v_emp.other_deduction_inr;
        v_before_adv := GREATEST(v_gross - (v_pf + v_esi + v_pt + v_other), 0);
        v_adv_recov := LEAST(v_emp.advance_balance_inr, v_before_adv);
        v_net := GREATEST(round(v_before_adv - v_adv_recov, 2), 0);

        INSERT INTO public.payroll_runs (
            employee_id, payroll_month, status, divisor_basis, applicable_divisor_days,
            present_days, half_days, paid_leave_days, unpaid_leave_days, weekly_holiday_days, public_holiday_days,
            approved_overtime_hours, overtime_multiplier, approved_monthly_salary_inr,
            absence_deduction_inr, overtime_pay_inr, gross_earned_inr,
            pf_deduction_inr, esi_deduction_inr, professional_tax_inr, other_deductions_inr,
            advance_recovered_inr, net_pay_inr, is_production_direct
        ) VALUES (
            v_emp.id, p_payroll_month, 'DRAFT', v_emp.salary_divisor_policy, v_divisor,
            v_present, v_half, v_paid_leave, v_unpaid_leave, v_weekly_hol, v_public_hol,
            v_ot_hours, v_policy.overtime_multiplier, v_emp.monthly_salary_inr,
            v_abs_ded, v_ot_pay, v_gross,
            v_pf, v_esi, v_pt, v_other,
            v_adv_recov, v_net, v_emp.is_production_direct
        )
        ON CONFLICT (employee_id, payroll_month) DO UPDATE SET
            status = 'DRAFT',
            divisor_basis = EXCLUDED.divisor_basis,
            applicable_divisor_days = EXCLUDED.applicable_divisor_days,
            present_days = EXCLUDED.present_days,
            half_days = EXCLUDED.half_days,
            paid_leave_days = EXCLUDED.paid_leave_days,
            unpaid_leave_days = EXCLUDED.unpaid_leave_days,
            weekly_holiday_days = EXCLUDED.weekly_holiday_days,
            public_holiday_days = EXCLUDED.public_holiday_days,
            approved_overtime_hours = EXCLUDED.approved_overtime_hours,
            overtime_multiplier = EXCLUDED.overtime_multiplier,
            approved_monthly_salary_inr = EXCLUDED.approved_monthly_salary_inr,
            absence_deduction_inr = EXCLUDED.absence_deduction_inr,
            overtime_pay_inr = EXCLUDED.overtime_pay_inr,
            gross_earned_inr = EXCLUDED.gross_earned_inr,
            pf_deduction_inr = EXCLUDED.pf_deduction_inr,
            esi_deduction_inr = EXCLUDED.esi_deduction_inr,
            professional_tax_inr = EXCLUDED.professional_tax_inr,
            other_deductions_inr = EXCLUDED.other_deductions_inr,
            advance_recovered_inr = EXCLUDED.advance_recovered_inr,
            net_pay_inr = EXCLUDED.net_pay_inr,
            is_production_direct = EXCLUDED.is_production_direct;

        v_count := v_count + 1;
    END LOOP;
    RETURN v_count;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_save_bom(p_payload jsonb)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_prod_id UUID;
    v_bom_id UUID;
    v_line JSONB;
    v_line_no SMALLINT := 0;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role NOT IN ('OWNER', 'SALES_DISPATCH') THEN
            RAISE EXCEPTION 'Unauthorized role for BOM management.';
        END IF;
    END IF;

    v_prod_id := (p_payload->>'product_id')::uuid;
    IF NOT EXISTS (SELECT 1 FROM public.finished_products WHERE id = v_prod_id) THEN
        RAISE EXCEPTION 'Finished product not found.';
    END IF;
    IF jsonb_array_length(COALESCE(p_payload->'lines', '[]'::jsonb)) = 0 THEN
        RAISE EXCEPTION 'At least one BOM line is required.';
    END IF;

    UPDATE public.bom_headers SET is_active = false WHERE product_id = v_prod_id AND is_active = true;

    INSERT INTO public.bom_headers (
        product_id, customer_name, design_code, version_label, effective_from_date, is_active, notes
    ) VALUES (
        v_prod_id,
        COALESCE(p_payload->>'customer_name', ''),
        COALESCE(NULLIF(trim(p_payload->>'design_code'), ''), 'DESIGN-1'),
        COALESCE(NULLIF(trim(p_payload->>'version_label'), ''), 'v1.0'),
        COALESCE((p_payload->>'effective_from_date')::date, CURRENT_DATE),
        true,
        COALESCE(p_payload->>'notes', '')
    ) RETURNING id INTO v_bom_id;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p_payload->'lines') LOOP
        v_line_no := v_line_no + 1;
        INSERT INTO public.bom_lines (
            bom_id, line_no, item_type, material_code, item_name, uom,
            standard_qty_per_pair, normal_wastage_percent, manual_unit_rate_inr
        ) VALUES (
            v_bom_id,
            v_line_no,
            COALESCE((v_line->>'item_type')::bom_item_type, 'RAW_MATERIAL'),
            NULLIF(upper(trim(COALESCE(v_line->>'material_code', ''))), ''),
            trim(v_line->>'item_name'),
            COALESCE((v_line->>'uom')::bom_uom, 'GRAM'),
            (v_line->>'standard_qty_per_pair')::numeric,
            COALESCE((v_line->>'normal_wastage_percent')::numeric, 0),
            COALESCE((v_line->>'manual_unit_rate_inr')::numeric, 0)
        );
    END LOOP;
    RETURN v_bom_id;
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_save_costing_policy(p_payload jsonb)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can update costing policy.';
        END IF;
    END IF;

    INSERT INTO public.costing_policies (
        id, normal_capacity_pairs_per_month, normal_machine_hours_per_month, allocation_basis,
        default_standard_labour_per_pair_inr, default_packing_per_pair_inr, default_electricity_per_pair_inr,
        default_factory_rent_monthly_inr, default_depreciation_monthly_inr, default_other_prod_overhead_monthly_inr,
        default_admin_selling_monthly_inr, overtime_multiplier, standard_daily_hours, updated_at
    ) VALUES (
        1,
        COALESCE((p_payload->>'normal_capacity_pairs_per_month')::integer, 5000),
        COALESCE((p_payload->>'normal_machine_hours_per_month')::numeric, 1600),
        COALESCE((p_payload->>'allocation_basis')::overhead_allocation_basis, 'NORMAL_CAPACITY_PAIRS'),
        COALESCE((p_payload->>'default_standard_labour_per_pair_inr')::numeric, 6.50),
        COALESCE((p_payload->>'default_packing_per_pair_inr')::numeric, 2.00),
        COALESCE((p_payload->>'default_electricity_per_pair_inr')::numeric, 1.80),
        COALESCE((p_payload->>'default_factory_rent_monthly_inr')::numeric, 12000),
        COALESCE((p_payload->>'default_depreciation_monthly_inr')::numeric, 8000),
        COALESCE((p_payload->>'default_other_prod_overhead_monthly_inr')::numeric, 5000),
        COALESCE((p_payload->>'default_admin_selling_monthly_inr')::numeric, 15000),
        COALESCE((p_payload->>'overtime_multiplier')::numeric, 1.50),
        COALESCE((p_payload->>'standard_daily_hours')::numeric, 8.00),
        now()
    )
    ON CONFLICT (id) DO UPDATE SET
        normal_capacity_pairs_per_month = EXCLUDED.normal_capacity_pairs_per_month,
        normal_machine_hours_per_month = EXCLUDED.normal_machine_hours_per_month,
        allocation_basis = EXCLUDED.allocation_basis,
        default_standard_labour_per_pair_inr = EXCLUDED.default_standard_labour_per_pair_inr,
        default_packing_per_pair_inr = EXCLUDED.default_packing_per_pair_inr,
        default_electricity_per_pair_inr = EXCLUDED.default_electricity_per_pair_inr,
        default_factory_rent_monthly_inr = EXCLUDED.default_factory_rent_monthly_inr,
        default_depreciation_monthly_inr = EXCLUDED.default_depreciation_monthly_inr,
        default_other_prod_overhead_monthly_inr = EXCLUDED.default_other_prod_overhead_monthly_inr,
        default_admin_selling_monthly_inr = EXCLUDED.default_admin_selling_monthly_inr,
        overtime_multiplier = EXCLUDED.overtime_multiplier,
        standard_daily_hours = EXCLUDED.standard_daily_hours,
        updated_at = now();
END;
$function$;

CREATE OR REPLACE FUNCTION public.rpc_upsert_employee(p_payload jsonb)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
DECLARE
    v_role app_role;
    v_emp_id UUID;
    v_code TEXT;
    v_existing_id UUID;
BEGIN
    IF auth.uid() IS NOT NULL THEN
        SELECT role INTO v_role FROM public.user_profiles WHERE id = auth.uid() AND is_active = true;
        IF v_role IS NULL OR v_role <> 'OWNER' THEN
            RAISE EXCEPTION 'Only OWNER can create or edit Employee Master and salary/bank details.';
        END IF;
    END IF;

    v_existing_id := NULLIF(p_payload->>'id', '')::uuid;
    v_code := upper(trim(p_payload->>'employee_code'));
    IF v_code = '' OR trim(COALESCE(p_payload->>'name', '')) = '' THEN
        RAISE EXCEPTION 'Employee code and name are required.';
    END IF;

    PERFORM set_config('hooyah.posting_context', '1', true);

    IF v_existing_id IS NOT NULL THEN
        UPDATE public.employees
           SET employee_code = v_code,
               name = trim(p_payload->>'name'),
               designation = COALESCE(NULLIF(trim(p_payload->>'designation'), ''), 'Role to be configured'),
               department = COALESCE(NULLIF(trim(p_payload->>'department'), ''), 'Knitting Floor'),
               joining_date = COALESCE((p_payload->>'joining_date')::date, joining_date),
               basic_salary_inr = COALESCE((p_payload->>'basic_salary_inr')::numeric, basic_salary_inr),
               hra_inr = COALESCE((p_payload->>'hra_inr')::numeric, hra_inr),
               allowances_inr = COALESCE((p_payload->>'allowances_inr')::numeric, allowances_inr),
               is_production_direct = COALESCE((p_payload->>'is_production_direct')::boolean, is_production_direct),
               employment_status = COALESCE((p_payload->>'employment_status')::employment_status, employment_status),
               bank_name = COALESCE(p_payload->>'bank_name', bank_name),
               bank_account_no = COALESCE(p_payload->>'bank_account_no', bank_account_no),
               ifsc_code = upper(COALESCE(p_payload->>'ifsc_code', ifsc_code)),
               working_calendar = COALESCE((p_payload->>'working_calendar')::working_calendar_type, working_calendar),
               paid_leave_entitlement_days = COALESCE((p_payload->>'paid_leave_entitlement_days')::numeric, paid_leave_entitlement_days),
               pf_applicable = COALESCE((p_payload->>'pf_applicable')::boolean, pf_applicable),
               pf_employee_percent = COALESCE((p_payload->>'pf_employee_percent')::numeric, pf_employee_percent),
               esi_applicable = COALESCE((p_payload->>'esi_applicable')::boolean, esi_applicable),
               esi_employee_percent = COALESCE((p_payload->>'esi_employee_percent')::numeric, esi_employee_percent),
               professional_tax_inr = COALESCE((p_payload->>'professional_tax_inr')::numeric, professional_tax_inr),
               other_deduction_inr = COALESCE((p_payload->>'other_deduction_inr')::numeric, other_deduction_inr),
               salary_divisor_policy = COALESCE((p_payload->>'salary_divisor_policy')::salary_divisor_policy, salary_divisor_policy),
               configured_divisor_days = COALESCE((p_payload->>'configured_divisor_days')::integer, configured_divisor_days),
               updated_at = now()
         WHERE id = v_existing_id
         RETURNING id INTO v_emp_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'Employee not found.'; END IF;
    ELSE
        INSERT INTO public.employees (
            employee_code, name, designation, department, joining_date,
            basic_salary_inr, hra_inr, allowances_inr, is_production_direct, employment_status,
            bank_name, bank_account_no, ifsc_code, working_calendar, paid_leave_entitlement_days,
            pf_applicable, pf_employee_percent, esi_applicable, esi_employee_percent,
            professional_tax_inr, other_deduction_inr, salary_divisor_policy, configured_divisor_days,
            opening_advance_balance_inr
        ) VALUES (
            v_code,
            trim(p_payload->>'name'),
            COALESCE(NULLIF(trim(p_payload->>'designation'), ''), 'Role to be configured'),
            COALESCE(NULLIF(trim(p_payload->>'department'), ''), 'Knitting Floor'),
            COALESCE((p_payload->>'joining_date')::date, CURRENT_DATE),
            COALESCE((p_payload->>'basic_salary_inr')::numeric, 0),
            COALESCE((p_payload->>'hra_inr')::numeric, 0),
            COALESCE((p_payload->>'allowances_inr')::numeric, 0),
            COALESCE((p_payload->>'is_production_direct')::boolean, true),
            COALESCE((p_payload->>'employment_status')::employment_status, 'ACTIVE'),
            COALESCE(p_payload->>'bank_name', ''),
            COALESCE(p_payload->>'bank_account_no', ''),
            upper(COALESCE(p_payload->>'ifsc_code', '')),
            COALESCE((p_payload->>'working_calendar')::working_calendar_type, 'MON_SAT'),
            COALESCE((p_payload->>'paid_leave_entitlement_days')::numeric, 12),
            COALESCE((p_payload->>'pf_applicable')::boolean, false),
            COALESCE((p_payload->>'pf_employee_percent')::numeric, 0),
            COALESCE((p_payload->>'esi_applicable')::boolean, false),
            COALESCE((p_payload->>'esi_employee_percent')::numeric, 0),
            COALESCE((p_payload->>'professional_tax_inr')::numeric, 0),
            COALESCE((p_payload->>'other_deduction_inr')::numeric, 0),
            COALESCE((p_payload->>'salary_divisor_policy')::salary_divisor_policy, 'CALENDAR_DAYS_IN_MONTH'),
            COALESCE((p_payload->>'configured_divisor_days')::integer, 26),
            COALESCE((p_payload->>'opening_advance_balance_inr')::numeric, 0)
        ) RETURNING id INTO v_emp_id;
    END IF;
    RETURN v_emp_id;
END;
$function$;
