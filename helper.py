


from sqlalchemy import text
from connection import DBConnection
import redis


class Helper:
    def __init__(self):
        self.db_connection = DBConnection()
        self.engine = self.db_connection.create_db_connection()
        self.redis_client = redis.Redis(host='localhost', port=6379, db=0)


    def getting_buy_and_product_view_logs_insights(self, country=237, days=30):
        """
        Questions both 'buy_logs' and 'product_view_logs' will help me answer:
        -What day of the week do people buy?
        -What day do views actually translate to purchases?
        and - Insights between day, time, purchases, and categories
            
        Will return a JSON dictionary, containing all insights.
        """    
            
        # QUERY 1: Purchases of the week.
        # DAYNAME() will help turn  a date into "Monday", "Tuesday", etc.
        # GROUP BY collapses all Monday buys(for example), into one row
        # COUNT(*) counts how many buys happened that specific day
        # ORDER BY total_buys DESC prioritizes the busiest day first
        buys_day_to_day_query = """
            SELECT
                DAYNAME(bl.created_at) AS day_name,
                DAYOFWEEK(bl.created_at) AS day_number,
                COUNT(*) as total_buys
            FROM buyam.buy_logs bl
            JOIN buyam.products p ON bl.product_id = p.id
            WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                AND p.country = :country
                AND p.deleted_at IS NULL
            GROUP BY day_name, day_number
            ORDER BY total_buys DESC;      
        """
            
        # QUERY 2: Views by the day of the week
        views_by_day_query = """
            SELECT 
                DAYNAME(pvl.created_at) AS day_name,
                DAYOFWEEK(pvl.created_at) AS day_number,
                COUNT(*) as total_views
            FROM buyam.product_view_logs pvl
            JOIN buyam.products p ON pvl.product_id = p.id
            WHERE pvl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                AND p.country = :country
                AND p.deleted_at IS NULL
            GROUP BY day_name, day_number
            ORDER BY total_views DESC;      
        """
            
        # QUERY 3: View-to-purchase CONVERSATION by day
        # WITH creates two temporary tables (daily_views, daily_buys)
        # Then we JOIN  the above to compute: (buys/views) * 100 = conversation %
        # COALESCE(X, 0) means "if x is NULL, use 0 instead"
        # LEFT JOIN keeps days that have views, but zero buys
        conversation_by_day_query = """
            WITH daily_views AS (
                SELECT
                    DAYNAME(pvl.created_at) AS day_name,
                    DAYOFWEEK(pvl.created_at) AS day_number,
                    COUNT(*) as total_views
                FROM buyam.product_view_logs pvl
                JOIN buyam.products p ON pvl.product_id = p.id
                WHERE pvl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                    AND p.country = :country AND p.deleted_at IS NULL
                GROUP BY day_name, day_number      
            ),
            daily_buys AS (
                SELECT
                    DAYNAME(bl.created_at) AS day_name,
                    DAYOFWEEK(bl.created_at) AS day_number,
                    COUNT(*) AS total_buys
                FROM buyam.buy_logs bl
                JOIN buyam.products p ON bl.product_id = p.id
                WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                    AND p.country = :country AND p.deleted_at IS NULL
                GROUP BY day_name, day_number      
            )
            SELECT
                dv.day_name,
                dv.day_number,
                dv.total_views,
                COALESCE(db.total_buys, 0) AS total_buys,
                ROUND(
                    (COALESCE(db.total_buys, 0) / dv.total_views) *100, 2
                ) AS conversion_rate_percent
            FROM daily_views dv
            LEFT JOIN daily_buys db ON dv.day_number = db.day_number
            ORDER BY conversion_rate_percent DESC;
        """  
            
        # QUERY 4: Purchases by HOUR of the day
        # HOUR() extracts 0-23 from a timestamp
        # For example "Most buys happen at 2 PM(hour 14)"
        buys_by_hour_query = """
            SELECT
                HOUR(bl.created_at) AS hour_of_day,
                COUNT(*) AS total_buys
            FROM buyam.buy_logs bl
            JOIN buyam.products p ON bl.product_id = p.id
            WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                AND p.country = :country AND p.deleted_at IS NULL
            GROUP BY hour_of_day
            ORDER BY total_buys DESC;      
        """ 
            
        # QUERY 5: Top categories by purchases
        # JOINs products ---> categories to get the category names
        top_categories_query = """
            SELECT
                c.name AS category_name,
                COUNT(*) AS total_buys,
                ROUND(AVG(p.price), 0) AS avg_price
            FROM buyam.buy_logs bl
            JOIN buyam.products p ON bl.product_id = p.id 
            JOIN buyam.categories c ON p.category_id = c.id
            WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                AND p.country = :country AND p.deleted_at IS NULL
            GROUP BY c.name
            ORDER BY total_buys DESC
            LIMIT 15;     
        """ 
            
        # QUERY 6: Category CONVERSION rate
        # i.e, which categories' views actually turn into buys
        category_conversion_query = """
            WITH cat_views AS (
                SELECT c.id AS cat_id, c.name AS category_name, COUNT(*) AS total_views
                FROM buyam.product_view_logs pvl
                JOIN buyam.products p ON pvl.product_id = p.id
                JOIN buyam.categories c ON p.category_id = c.id
                WHERE pvl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                    AND p.country = :country AND p.deleted_at IS NULL
                GROUP BY c.id, c.name  
            ),
            cat_buys AS (
                SELECT c.id AS cat_id, COUNT(*) as total_buys
                FROM buyam.buy_logs bl
                JOIN buyam.products p ON bl.product_id = p.id
                JOIN buyam.categories c ON p.category_id = c.id
                WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                    AND p.country = :country AND p.deleted_at IS NULL
                GROUP BY c.id  
            )
            SELECT
                cv.category_name,
                cv.total_views,
                COALESCE(cb.total_buys, 0) AS total_buys,
                ROUND((COALESCE(cb.total_buys, 0) / cv.total_views) * 100, 2) AS conversion_rate_percent
            FROM cat_views cv
            LEFT JOIN cat_buys cb ON cv.cat_id = cb.cat_id
            ORDER BY conversion_rate_percent DESC
            LIMIT 15;    
        """
            
        # QUERY 7: Best day + hour COMBINATION
        # For example, "Wednesday at 2PM has the most buys"
        best_day_hour_query = """
            SELECT
                DAYNAME(bl.created_at) AS day_name,
                HOUR(bl.created_at) AS hour_of_day,
                COUNT(*) AS total_buys
            FROM buyam.buy_logs bl
            JOIN buyam.products p ON bl.product_id = p.id
            WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
                AND p.country = :country AND p.deleted_at IS NULL
            GROUP BY day_name, hour_of_day
            ORDER BY total_buys DESC
            LIMIT 20;      
        """
            
        # QUERY 8: Buys by button 
        # Because we have buy_logs that have the button_type = "call" or "WhatsAPP"
        # We'll see which of the above button type/contact method will lead to more purchases
        buys_by_button_type_query = """
            SELECT
                bl.button_type,
                COUNT(*) AS total_buys
            FROM buyam.buy_logs bl
            JOIN buyam.products p ON bl.product_id = p.id
            WHERE bl.created_at >= DATE_SUB(CURDATE(), INTERVAL :days DAY) 
                AND p.country = :country AND p.deleted_at IS NULL 
            GROUP BY bl.button_type
            ORDER BY total_buys DESC;    
        """
            
        # -----Executing all of our above querires now---------
        # Pattern: self.engine() to open a connection
        #          text(query) is what wraps all raw SQL, for our SQLAlchemy
        #          dict(row._mapping) will convert each row into a dictionary(dict)
        query_params = {"days": days, "country": country}
        
        with self.engine.begin() as connection:
            buys_day_to_day = [
                dict(row._mapping)
                for row in connection.execute(text(buys_day_to_day_query), query_params).fetchall()
            ]
            views_by_day = [
                dict(row._mapping)
                for row in connection.execute(text(views_by_day_query), query_params).fetchall()
            ]
            conversion_by_day = [
                dict(row._mapping)
                for row in connection.execute(text(conversation_by_day_query), query_params).fetchall()
            ]
            buys_by_hour = [
                dict(row._mapping)
                for row in connection.execute(text(buys_by_hour_query), query_params).fetchall()
            ]
            top_categories = [
                dict(row._mapping)
                for row in connection.execute(text(top_categories_query), query_params).fetchall()
            ]
            category_conversion = [
                dict(row._mapping)
                for row in connection.execute(text(category_conversion_query), query_params).fetchall()
            ]
            best_day_hour = [
                dict(row._mapping)
                for row in connection.execute(text(best_day_hour_query), query_params).fetchall()
            ]
            buys_by_button_type = [
                dict(row._mapping)
                for row in connection.execute(text(buys_by_button_type_query), query_params).fetchall()
            ]
        
        # Final Step: Creating a summary, so that our API response begins with key takeaways
        summary = {}
        if buys_day_to_day:
            summary["peak_buy_data"] = buys_day_to_day[0]["day_name"]
            summary["peak_buy_day_to_day_count"] = int(buys_day_to_day[0]["total_buys"])
        if views_by_day:
            summary["peak_view_day"] = views_by_day[0]["day_name"]
            summary["peak_view_day_count"] = int(views_by_day[0]["total_views"]) 
        if buys_by_hour:
            summary["peak_buy_hour"] = f"{buys_by_hour[0]['hour_of_day']}:00"
        if conversion_by_day:
            best = max(conversion_by_day, key=lambda x: x["conversion_rate_percent"])
            summary["best_coversion_day"] = best["day_name"]
            summary["best_conversion_rate"] = f"{best['conversion_rate_percent']}%"
        if best_day_hour:
            t = best_day_hour[0]
            summary["best_time_to_sell"] = f"{t['day_name']} at {t['hour_of_day']}:00"
        if top_categories:
            summary["top_bought_category"] = top_categories[0]["category_name"]
        if buys_by_button_type:
            summary["preferred_contact_method"] = buys_by_button_type[0]["button_type"]
            
            
        # -----RETURNING EVERYTHING NOW AS ONE DICT------
        # jsonify() in routes.py will convert this to JSON automatically
        return {
            "summary": summary,
            "buys_day_to_day": buys_day_to_day,
            "views_by_day": views_by_day,
            "view_to_purchase_conversion_by_day": conversion_by_day,
            "buys_by_hour": buys_by_hour,
            "top_categories_by_purchases": top_categories,
            "category_conversion_rates": category_conversion,
            "best_day_hour_combinations": best_day_hour,
            "buys_by_contact_method": buys_by_button_type,
            "analysis_period_days": days,
            "country": country    
        }                          
                    
            
            
                