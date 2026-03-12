from flask import request, jsonify

class helper:
    
    @api.route("/analytics-insights", methods=["GET"])
    def get_analytics_insights():
        """Returns the buy/view log insights as JSON """
        try:
            days = request.args.get('days', default=30, type=int)
            country = request.args.get('country', default=237, type=int)
            
            insights = helper.getting_buy_and_product_view_logs_insights(
                country = country, days=days  
            )    
            
            return jsonify({
                "success": True,
                "message": "Analytics insights generated successfully",
                "data":  insights
            }), 200
            
        
        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"Failed to generate insights: {str(e)}",
                "data": None                  
            }), 500