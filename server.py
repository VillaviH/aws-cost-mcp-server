#!/usr/bin/env python3
"""
AWS Cost Explorer MCP Server
Servidor MCP para consultar costos y pricing de AWS
"""

import json
import sys
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import boto3
from botocore.exceptions import ClientError

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Clientes AWS - Se crearán dinámicamente para evitar caché de credenciales
# ce_client = boto3.client('ce')  # Cost Explorer
# support_client = boto3.client('support', region_name='us-east-1')


class AWSCostMCPServer:
    """Servidor MCP para AWS Cost Explorer"""
    
    def __init__(self):
        # Crear clientes frescos en cada inicialización
        self.ce_client = None
        self.support_client = None
        self.ec2_client = None
        self.cloudwatch_client = None
        self.tools = {
            "get_current_costs": self.get_current_costs,
            "get_costs_by_service": self.get_costs_by_service,
            "get_cost_forecast": self.get_cost_forecast,
            "get_cost_anomalies": self.get_cost_anomalies,
            "get_savings_recommendations": self.get_savings_recommendations,
            "get_costs_by_tag": self.get_costs_by_tag,
            "get_cost_trends": self.get_cost_trends,
            "get_ri_coverage": self.get_ri_coverage,
            "get_daily_costs": self.get_daily_costs,
            "get_yearly_costs": self.get_yearly_costs,
            "get_ec2_instances": self.get_ec2_instances,
            "get_ec2_cost_optimization": self.get_ec2_cost_optimization,
            "get_instance_recommendations": self.get_instance_recommendations,
            "generate_cost_report": self.generate_cost_report,
        }
    
    def _get_ce_client(self):
        """Obtiene un cliente de Cost Explorer fresco"""
        if self.ce_client is None:
            # Forzar recarga de credenciales
            import boto3
            session = boto3.Session()
            self.ce_client = session.client('ce')
        return self.ce_client
    
    def _get_support_client(self):
        """Obtiene un cliente de Support fresco"""
        if self.support_client is None:
            import boto3
            session = boto3.Session()
            self.support_client = session.client('support', region_name='us-east-1')
        return self.support_client
    
    def _get_ec2_client(self):
        """Obtiene un cliente de EC2 fresco"""
        if self.ec2_client is None:
            import boto3
            session = boto3.Session()
            self.ec2_client = session.client('ec2')
        return self.ec2_client
    
    def _get_cloudwatch_client(self):
        """Obtiene un cliente de CloudWatch fresco"""
        if self.cloudwatch_client is None:
            import boto3
            session = boto3.Session()
            self.cloudwatch_client = session.client('cloudwatch')
        return self.cloudwatch_client
    
    def get_current_costs(self, period: str = "month", granularity: str = "MONTHLY") -> Dict[str, Any]:
        """
        Obtiene costos del período actual
        
        Args:
            period: "today", "week", "month", "quarter", "year"
            granularity: "DAILY" o "MONTHLY"
        """
        try:
            ce_client = self._get_ce_client()
            
            # Calcular fechas según período
            today = datetime.now().date()
            end_date = today + timedelta(days=1)  # AWS API end date is exclusive
            
            if period == "today":
                start_date = today
                granularity = "DAILY"
            elif period == "week":
                start_date = today - timedelta(days=7)
                granularity = "DAILY"
            elif period == "month":
                start_date = today.replace(day=1)
            elif period == "quarter":
                quarter_start_month = ((today.month - 1) // 3) * 3 + 1
                start_date = today.replace(month=quarter_start_month, day=1)
            elif period == "year":
                start_date = today.replace(month=1, day=1)
            else:
                start_date = today.replace(day=1)
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity=granularity,
                Metrics=['UnblendedCost', 'UsageQuantity']
            )
            
            # Procesar resultados
            total_cost = 0
            results = []
            
            for result in response['ResultsByTime']:
                cost = float(result['Total']['UnblendedCost']['Amount'])
                total_cost += cost
                results.append({
                    'period': result['TimePeriod'],
                    'cost': round(cost, 2),
                    'currency': result['Total']['UnblendedCost']['Unit']
                })
            
            return {
                'success': True,
                'period': period,
                'start_date': start_date.strftime('%Y-%m-%d'),
                'end_date': today.strftime('%Y-%m-%d'),  # Show actual end date, not API end date
                'total_cost': round(total_cost, 2),
                'currency': 'USD',
                'details': results
            }
            
        except ClientError as e:
            logger.error(f"Error getting current costs: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_costs_by_service(
        self, 
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        top_n: int = 10
    ) -> Dict[str, Any]:
        """
        Desglose de costos por servicio AWS
        
        Args:
            start_date: Fecha inicio (YYYY-MM-DD)
            end_date: Fecha fin (YYYY-MM-DD) - inclusive
            top_n: Top N servicios más costosos
        """
        try:
            # Fechas por defecto: mes actual completo
            today = datetime.now().date()
            if not end_date:
                # Add 1 day because AWS API end date is exclusive
                api_end_date = (today + timedelta(days=1)).strftime('%Y-%m-%d')
                display_end_date = today.strftime('%Y-%m-%d')
            else:
                # User provided end date - add 1 day for API
                end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                api_end_date = (end_dt + timedelta(days=1)).strftime('%Y-%m-%d')
                display_end_date = end_date
                
            if not start_date:
                start = today.replace(day=1)
                start_date = start.strftime('%Y-%m-%d')
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date,
                    'End': api_end_date
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost'],
                GroupBy=[
                    {
                        'Type': 'DIMENSION',
                        'Key': 'SERVICE'
                    }
                ]
            )
            
            # Procesar y ordenar por costo
            # Agregar costos por servicio a través de todos los períodos
            services_dict = {}
            total_cost = 0
            
            for result in response['ResultsByTime']:
                for group in result['Groups']:
                    service_name = group['Keys'][0]
                    cost = float(group['Metrics']['UnblendedCost']['Amount'])
                    
                    if cost > 0:
                        if service_name in services_dict:
                            services_dict[service_name] += cost
                        else:
                            services_dict[service_name] = cost
                        total_cost += cost
            
            # Convertir a lista y ordenar
            services = [
                {'service': name, 'cost': round(cost, 2)}
                for name, cost in services_dict.items()
            ]
            services.sort(key=lambda x: x['cost'], reverse=True)
            
            # Top N servicios
            top_services = services[:top_n]
            other_cost = sum(s['cost'] for s in services[top_n:])
            
            if other_cost > 0:
                top_services.append({
                    'service': 'Others',
                    'cost': round(other_cost, 2)
                })
            
            return {
                'success': True,
                'start_date': start_date,
                'end_date': display_end_date,
                'total_cost': round(total_cost, 2),
                'currency': 'USD',
                'top_services': top_services,
                'total_services': len(services)
            }
            
        except ClientError as e:
            logger.error(f"Error getting costs by service: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_cost_forecast(self, months: int = 1) -> Dict[str, Any]:
        """
        Proyección de costos futuros
        
        Args:
            months: Número de meses a proyectar
        """
        try:
            start_date = datetime.now().date()
            end_date = start_date + timedelta(days=30 * months)
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_forecast(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Metric='UNBLENDED_COST',
                Granularity='MONTHLY'
            )
            
            forecast_cost = float(response['Total']['Amount'])
            
            return {
                'success': True,
                'forecast_period': f"{months} month(s)",
                'start_date': start_date.strftime('%Y-%m-%d'),
                'end_date': end_date.strftime('%Y-%m-%d'),
                'forecasted_cost': round(forecast_cost, 2),
                'currency': 'USD'
            }
            
        except ClientError as e:
            logger.error(f"Error getting cost forecast: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_cost_anomalies(self, days: int = 30) -> Dict[str, Any]:
        """
        Detecta anomalías en el gasto
        
        Args:
            days: Días a analizar
        """
        try:
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=days)
            
            # Obtener costos diarios
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost']
            )
            
            # Calcular estadísticas
            costs = [
                float(r['Total']['UnblendedCost']['Amount']) 
                for r in response['ResultsByTime']
            ]
            
            avg_cost = sum(costs) / len(costs)
            max_cost = max(costs)
            min_cost = min(costs)
            
            # Detectar anomalías (> 50% sobre promedio)
            threshold = avg_cost * 1.5
            anomalies = []
            
            for result in response['ResultsByTime']:
                cost = float(result['Total']['UnblendedCost']['Amount'])
                if cost > threshold:
                    anomalies.append({
                        'date': result['TimePeriod']['Start'],
                        'cost': round(cost, 2),
                        'deviation': round(((cost - avg_cost) / avg_cost) * 100, 1)
                    })
            
            return {
                'success': True,
                'period_days': days,
                'average_daily_cost': round(avg_cost, 2),
                'max_daily_cost': round(max_cost, 2),
                'min_daily_cost': round(min_cost, 2),
                'anomalies_detected': len(anomalies),
                'anomalies': anomalies,
                'currency': 'USD'
            }
            
        except ClientError as e:
            logger.error(f"Error detecting anomalies: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_savings_recommendations(self, category: str = "all") -> Dict[str, Any]:
        """
        Recomendaciones de ahorro de AWS
        
        Args:
            category: "compute", "storage", "database", "all"
        """
        try:
            # Mapeo de categorías a checks de Trusted Advisor
            check_mapping = {
                "compute": ["Underutilized Amazon EC2 Instances"],
                "storage": ["Amazon EBS Snapshots", "Unassociated Elastic IP Addresses"],
                "database": ["Amazon RDS Idle DB Instances"],
                "all": None
            }
            
            # Obtener checks de Trusted Advisor
            support_client = self._get_support_client()
            checks_response = support_client.describe_trusted_advisor_checks(
                language='en'
            )
            
            recommendations = []
            total_savings = 0
            
            for check in checks_response['checks']:
                if check['category'] == 'cost_optimizing':
                    # Filtrar por categoría si se especifica
                    if category != "all":
                        if check['name'] not in check_mapping.get(category, []):
                            continue
                    
                    try:
                        result = support_client.describe_trusted_advisor_check_result(
                            checkId=check['id'],
                            language='en'
                        )
                        
                        check_result = result['result']
                        
                        if check_result['status'] != 'ok':
                            flagged_resources = len(check_result.get('flaggedResources', []))
                            
                            if flagged_resources > 0:
                                # Estimar ahorro (simplificado)
                                estimated_savings = flagged_resources * 50  # $50 por recurso
                                total_savings += estimated_savings
                                
                                recommendations.append({
                                    'check': check['name'],
                                    'category': check['category'],
                                    'status': check_result['status'],
                                    'flagged_resources': flagged_resources,
                                    'estimated_monthly_savings': estimated_savings
                                })
                    except ClientError:
                        # Algunos checks pueden no estar disponibles
                        continue
            
            return {
                'success': True,
                'category': category,
                'total_recommendations': len(recommendations),
                'estimated_monthly_savings': round(total_savings, 2),
                'currency': 'USD',
                'recommendations': recommendations
            }
            
        except ClientError as e:
            logger.error(f"Error getting savings recommendations: {e}")
            return {
                'success': False,
                'error': str(e),
                'note': 'Trusted Advisor requires Business or Enterprise support plan'
            }
    
    def get_costs_by_tag(
        self,
        tag_key: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Costos agrupados por tags
        
        Args:
            tag_key: Nombre del tag (ej: "Environment", "Project")
            start_date: Fecha inicio
            end_date: Fecha fin
        """
        try:
            if not end_date:
                end_date = datetime.now().date().strftime('%Y-%m-%d')
            if not start_date:
                start = datetime.now().date().replace(day=1)
                start_date = start.strftime('%Y-%m-%d')
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date,
                    'End': end_date
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost'],
                GroupBy=[
                    {
                        'Type': 'TAG',
                        'Key': tag_key
                    }
                ]
            )
            
            tags_costs = []
            total_cost = 0
            
            for result in response['ResultsByTime']:
                for group in result['Groups']:
                    tag_value = group['Keys'][0].replace(f'{tag_key}$', '')
                    cost = float(group['Metrics']['UnblendedCost']['Amount'])
                    
                    if cost > 0:
                        tags_costs.append({
                            'tag_value': tag_value,
                            'cost': round(cost, 2)
                        })
                        total_cost += cost
            
            tags_costs.sort(key=lambda x: x['cost'], reverse=True)
            
            return {
                'success': True,
                'tag_key': tag_key,
                'start_date': start_date,
                'end_date': end_date,
                'total_cost': round(total_cost, 2),
                'currency': 'USD',
                'breakdown': tags_costs
            }
            
        except ClientError as e:
            logger.error(f"Error getting costs by tag: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_cost_trends(self, months: int = 6) -> Dict[str, Any]:
        """
        Análisis de tendencias de costos
        
        Args:
            months: Número de meses a analizar
        """
        try:
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=30 * months)
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost']
            )
            
            monthly_costs = []
            total_cost = 0
            
            for result in response['ResultsByTime']:
                cost = float(result['Total']['UnblendedCost']['Amount'])
                monthly_costs.append({
                    'month': result['TimePeriod']['Start'],
                    'cost': round(cost, 2)
                })
                total_cost += cost
            
            # Calcular tendencia
            if len(monthly_costs) >= 2:
                first_month = monthly_costs[0]['cost']
                last_month = monthly_costs[-1]['cost']
                trend_pct = ((last_month - first_month) / first_month) * 100 if first_month > 0 else 0
            else:
                trend_pct = 0
            
            avg_cost = total_cost / len(monthly_costs) if len(monthly_costs) > 0 else 0
            
            return {
                'success': True,
                'period_months': months,
                'start_date': start_date.strftime('%Y-%m-%d'),
                'end_date': end_date.strftime('%Y-%m-%d'),
                'monthly_breakdown': monthly_costs,
                'total_cost': round(total_cost, 2),
                'average_monthly_cost': round(avg_cost, 2),
                'trend_percentage': round(trend_pct, 1),
                'trend_direction': 'increasing' if trend_pct > 0 else 'decreasing',
                'currency': 'USD'
            }
            
        except ClientError as e:
            logger.error(f"Error getting cost trends: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_ri_coverage(self) -> Dict[str, Any]:
        """
        Cobertura de Reserved Instances
        """
        try:
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=30)
            
            ce_client = self._get_ce_client()
            response = ce_client.get_reservation_coverage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='MONTHLY'
            )
            
            coverage_data = []
            for result in response['CoveragesByTime']:
                coverage = result['Total']
                coverage_data.append({
                    'period': result['TimePeriod'],
                    'coverage_hours_percentage': coverage['CoverageHours']['CoverageHoursPercentage'],
                    'on_demand_cost': float(coverage['CoverageCost']['OnDemandCost'])
                })
            
            return {
                'success': True,
                'coverage_data': coverage_data,
                'currency': 'USD'
            }
            
        except ClientError as e:
            logger.error(f"Error getting RI coverage: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_daily_costs(
        self,
        start_date: str,
        end_date: str,
        group_by_service: bool = False
    ) -> Dict[str, Any]:
        """
        Obtiene costos diarios para un período específico
        
        Args:
            start_date: Fecha inicio (YYYY-MM-DD)
            end_date: Fecha fin (YYYY-MM-DD)
            group_by_service: Si True, agrupa por servicio
        """
        try:
            group_by = []
            if group_by_service:
                group_by = [{'Type': 'DIMENSION', 'Key': 'SERVICE'}]
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date,
                    'End': end_date
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost'],
                GroupBy=group_by
            )
            
            if group_by_service:
                # Agrupar por servicio
                daily_breakdown = []
                for result in response['ResultsByTime']:
                    date = result['TimePeriod']['Start']
                    services = []
                    day_total = 0
                    
                    for group in result['Groups']:
                        service_name = group['Keys'][0]
                        cost = float(group['Metrics']['UnblendedCost']['Amount'])
                        if cost > 0:
                            services.append({
                                'service': service_name,
                                'cost': round(cost, 2)
                            })
                            day_total += cost
                    
                    services.sort(key=lambda x: x['cost'], reverse=True)
                    
                    daily_breakdown.append({
                        'date': date,
                        'total_cost': round(day_total, 2),
                        'services': services
                    })
                
                # Encontrar día más caro
                max_day = max(daily_breakdown, key=lambda x: x['total_cost'])
                
                return {
                    'success': True,
                    'start_date': start_date,
                    'end_date': end_date,
                    'daily_breakdown': daily_breakdown,
                    'most_expensive_day': {
                        'date': max_day['date'],
                        'cost': max_day['total_cost'],
                        'top_service': max_day['services'][0] if max_day['services'] else None
                    },
                    'currency': 'USD'
                }
            else:
                # Solo totales diarios
                daily_costs = []
                total_cost = 0
                
                for result in response['ResultsByTime']:
                    date = result['TimePeriod']['Start']
                    cost = float(result['Total']['UnblendedCost']['Amount'])
                    daily_costs.append({
                        'date': date,
                        'cost': round(cost, 2)
                    })
                    total_cost += cost
                
                # Encontrar día más caro
                max_day = max(daily_costs, key=lambda x: x['cost'])
                
                return {
                    'success': True,
                    'start_date': start_date,
                    'end_date': end_date,
                    'total_cost': round(total_cost, 2),
                    'daily_costs': daily_costs,
                    'most_expensive_day': max_day,
                    'currency': 'USD'
                }
            
        except ClientError as e:
            logger.error(f"Error getting daily costs: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_yearly_costs(self, year: int) -> Dict[str, Any]:
        """
        Obtiene costos de un año específico, mes por mes
        
        Args:
            year: Año a consultar (ej: 2023, 2024, 2025)
        """
        try:
            # Verificar si el año está dentro del rango disponible (14 meses)
            current_date = datetime.now().date()
            oldest_available = current_date - timedelta(days=14*30)  # Aproximadamente 14 meses
            
            if year < oldest_available.year:
                return {
                    'success': False,
                    'error': f'Historical data not available for {year}. AWS Cost Explorer only keeps 14 months of data by default.',
                    'note': 'To access older data, enable "Historical data" in Cost Explorer settings or use AWS Cost and Usage Reports (CUR).',
                    'oldest_available_year': oldest_available.year
                }
            
            start_date = f"{year}-01-01"
            end_date = f"{year}-12-31"
            
            ce_client = self._get_ce_client()
            response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date,
                    'End': end_date
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost']
            )
            
            monthly_costs = []
            total_cost = 0
            max_month = {'month': '', 'cost': 0}
            min_month = {'month': '', 'cost': float('inf')}
            
            for result in response['ResultsByTime']:
                cost = float(result['Total']['UnblendedCost']['Amount'])
                month_start = result['TimePeriod']['Start']
                
                monthly_costs.append({
                    'month': month_start,
                    'cost': round(cost, 2)
                })
                total_cost += cost
                
                if cost > max_month['cost']:
                    max_month = {'month': month_start, 'cost': round(cost, 2)}
                
                if cost < min_month['cost']:
                    min_month = {'month': month_start, 'cost': round(cost, 2)}
            
            avg_cost = total_cost / len(monthly_costs) if len(monthly_costs) > 0 else 0
            
            return {
                'success': True,
                'year': year,
                'total_cost': round(total_cost, 2),
                'average_monthly_cost': round(avg_cost, 2),
                'most_expensive_month': max_month,
                'least_expensive_month': min_month,
                'monthly_breakdown': monthly_costs,
                'currency': 'USD'
            }
            
        except ClientError as e:
            error_msg = str(e)
            if 'historical data beyond 14 months' in error_msg.lower():
                return {
                    'success': False,
                    'error': f'AWS Cost Explorer only keeps 14 months of historical data by default.',
                    'note': 'To access data from {year}, you need to enable "Historical data" in Cost Explorer settings.',
                    'solution': 'Go to AWS Console → Billing → Cost Explorer → Settings → Enable Historical Data'
                }
            
            logger.error(f"Error getting yearly costs: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_ec2_instances(self, state: str = "running") -> Dict[str, Any]:
        """
        Lista instancias EC2 con información de costos
        
        Args:
            state: Estado de las instancias ("running", "stopped", "all")
        """
        try:
            ec2_client = self._get_ec2_client()
            
            # Filtros según estado
            filters = []
            if state != "all":
                filters.append({'Name': 'instance-state-name', 'Values': [state]})
            
            response = ec2_client.describe_instances(Filters=filters)
            
            instances = []
            total_monthly_cost = 0
            
            # Pricing aproximado por tipo de instancia (on-demand us-east-1)
            # Esto es una aproximación, los precios reales varían por región
            pricing_map = {
                't2.micro': 0.0116, 't2.small': 0.023, 't2.medium': 0.0464, 't2.large': 0.0928,
                't3.micro': 0.0104, 't3.small': 0.0208, 't3.medium': 0.0416, 't3.large': 0.0832, 't3.xlarge': 0.1664, 't3.2xlarge': 0.3328,
                't4g.micro': 0.0084, 't4g.small': 0.0168, 't4g.medium': 0.0336, 't4g.large': 0.0672,
                'm5.large': 0.096, 'm5.xlarge': 0.192, 'm5.2xlarge': 0.384, 'm5.4xlarge': 0.768,
                'm6g.large': 0.077, 'm6g.xlarge': 0.154, 'm6g.2xlarge': 0.308,
                'c5.large': 0.085, 'c5.xlarge': 0.17, 'c5.2xlarge': 0.34,
                'r5.large': 0.126, 'r5.xlarge': 0.252, 'r5.2xlarge': 0.504,
            }
            
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    instance_id = instance['InstanceId']
                    instance_type = instance['InstanceType']
                    state_name = instance['State']['Name']
                    launch_time = instance['LaunchTime'].strftime('%Y-%m-%d %H:%M:%S')
                    
                    # Obtener nombre de tags
                    name = 'N/A'
                    for tag in instance.get('Tags', []):
                        if tag['Key'] == 'Name':
                            name = tag['Value']
                            break
                    
                    # Calcular costo mensual estimado
                    hourly_cost = pricing_map.get(instance_type, 0.10)  # Default si no está en el map
                    monthly_cost = hourly_cost * 730  # 730 horas/mes promedio
                    
                    if state_name == 'running':
                        total_monthly_cost += monthly_cost
                    
                    instances.append({
                        'instance_id': instance_id,
                        'name': name,
                        'instance_type': instance_type,
                        'state': state_name,
                        'launch_time': launch_time,
                        'hourly_cost_estimate': round(hourly_cost, 4),
                        'monthly_cost_estimate': round(monthly_cost, 2),
                        'platform': instance.get('Platform', 'Linux/Unix'),
                        'availability_zone': instance['Placement']['AvailabilityZone']
                    })
            
            # Ordenar por costo mensual
            instances.sort(key=lambda x: x['monthly_cost_estimate'], reverse=True)
            
            return {
                'success': True,
                'total_instances': len(instances),
                'total_monthly_cost_estimate': round(total_monthly_cost, 2),
                'currency': 'USD',
                'instances': instances,
                'note': 'Costs are estimates based on on-demand pricing. Actual costs may vary by region, Reserved Instances, and Savings Plans.'
            }
            
        except ClientError as e:
            logger.error(f"Error getting EC2 instances: {e}")
            return {
                'success': False,
                'error': str(e),
                'note': 'Make sure the IAM user has ec2:DescribeInstances permission'
            }
    
    def get_ec2_cost_optimization(self, days: int = 7) -> Dict[str, Any]:
        """
        Analiza instancias EC2 y proporciona recomendaciones de optimización
        
        Args:
            days: Días de métricas a analizar para recomendaciones
        """
        try:
            ec2_client = self._get_ec2_client()
            cloudwatch_client = self._get_cloudwatch_client()
            
            # Obtener instancias en ejecución
            response = ec2_client.describe_instances(
                Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
            )
            
            recommendations = []
            total_potential_savings = 0
            
            end_time = datetime.now()
            start_time = end_time - timedelta(days=days)
            
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    instance_id = instance['InstanceId']
                    instance_type = instance['InstanceType']
                    
                    # Obtener nombre
                    name = 'N/A'
                    for tag in instance.get('Tags', []):
                        if tag['Key'] == 'Name':
                            name = tag['Value']
                            break
                    
                    try:
                        # Obtener métricas de CPU
                        cpu_response = cloudwatch_client.get_metric_statistics(
                            Namespace='AWS/EC2',
                            MetricName='CPUUtilization',
                            Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
                            StartTime=start_time,
                            EndTime=end_time,
                            Period=86400,  # 1 día
                            Statistics=['Average', 'Maximum']
                        )
                        
                        if cpu_response['Datapoints']:
                            avg_cpu = sum(d['Average'] for d in cpu_response['Datapoints']) / len(cpu_response['Datapoints'])
                            max_cpu = max(d['Maximum'] for d in cpu_response['Datapoints'])
                            
                            recommendation = None
                            potential_savings = 0
                            
                            # Lógica de recomendaciones
                            if avg_cpu < 10 and max_cpu < 20:
                                recommendation = f"STOP or DOWNSIZE: Very low utilization (avg {avg_cpu:.1f}%, max {max_cpu:.1f}%). Consider stopping or downsizing to smaller instance."
                                potential_savings = self._estimate_instance_cost(instance_type) * 0.5
                            elif avg_cpu < 25 and max_cpu < 40:
                                recommendation = f"DOWNSIZE: Low utilization (avg {avg_cpu:.1f}%, max {max_cpu:.1f}%). Consider downsizing to next smaller instance type."
                                potential_savings = self._estimate_instance_cost(instance_type) * 0.3
                            elif avg_cpu < 40:
                                recommendation = f"CONSIDER DOWNSIZE: Moderate-low utilization (avg {avg_cpu:.1f}%, max {max_cpu:.1f}%). Review if smaller instance would suffice."
                                potential_savings = self._estimate_instance_cost(instance_type) * 0.2
                            elif avg_cpu > 80:
                                recommendation = f"UPSIZE: High utilization (avg {avg_cpu:.1f}%, max {max_cpu:.1f}%). Consider upsizing for better performance."
                                potential_savings = 0
                            else:
                                recommendation = f"OPTIMAL: Good utilization (avg {avg_cpu:.1f}%, max {max_cpu:.1f}%)."
                                potential_savings = 0
                            
                            if potential_savings > 0:
                                total_potential_savings += potential_savings
                                recommendations.append({
                                    'instance_id': instance_id,
                                    'name': name,
                                    'instance_type': instance_type,
                                    'avg_cpu_utilization': round(avg_cpu, 2),
                                    'max_cpu_utilization': round(max_cpu, 2),
                                    'recommendation': recommendation,
                                    'potential_monthly_savings': round(potential_savings, 2),
                                    'current_monthly_cost': round(self._estimate_instance_cost(instance_type), 2)
                                })
                        
                    except ClientError as e:
                        logger.warning(f"Could not get metrics for {instance_id}: {e}")
                        continue
            
            # Ordenar por ahorro potencial
            recommendations.sort(key=lambda x: x.get('potential_monthly_savings', 0), reverse=True)
            
            return {
                'success': True,
                'analysis_period_days': days,
                'total_instances_analyzed': len(recommendations),
                'total_potential_monthly_savings': round(total_potential_savings, 2),
                'currency': 'USD',
                'recommendations': recommendations,
                'summary': {
                    'high_priority': len([r for r in recommendations if 'STOP' in r['recommendation'] or 'DOWNSIZE' in r['recommendation']]),
                    'medium_priority': len([r for r in recommendations if 'CONSIDER' in r['recommendation']]),
                    'optimal': len([r for r in recommendations if 'OPTIMAL' in r['recommendation']])
                }
            }
            
        except ClientError as e:
            logger.error(f"Error analyzing EC2 optimization: {e}")
            return {
                'success': False,
                'error': str(e),
                'note': 'Make sure the IAM user has ec2:DescribeInstances and cloudwatch:GetMetricStatistics permissions'
            }
    
    def get_instance_recommendations(self, instance_id: str, days: int = 7) -> Dict[str, Any]:
        """
        Obtiene recomendaciones específicas para una instancia EC2
        
        Args:
            instance_id: ID de la instancia EC2
            days: Días de métricas a analizar
        """
        try:
            ec2_client = self._get_ec2_client()
            cloudwatch_client = self._get_cloudwatch_client()
            
            # Obtener información de la instancia
            response = ec2_client.describe_instances(InstanceIds=[instance_id])
            
            if not response['Reservations']:
                return {
                    'success': False,
                    'error': f'Instance {instance_id} not found'
                }
            
            instance = response['Reservations'][0]['Instances'][0]
            instance_type = instance['InstanceType']
            state = instance['State']['Name']
            
            # Obtener nombre
            name = 'N/A'
            for tag in instance.get('Tags', []):
                if tag['Key'] == 'Name':
                    name = tag['Value']
                    break
            
            # Obtener métricas
            end_time = datetime.now()
            start_time = end_time - timedelta(days=days)
            
            cpu_response = cloudwatch_client.get_metric_statistics(
                Namespace='AWS/EC2',
                MetricName='CPUUtilization',
                Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,  # 1 hora
                Statistics=['Average', 'Maximum', 'Minimum']
            )
            
            # Analizar métricas
            if cpu_response['Datapoints']:
                datapoints = sorted(cpu_response['Datapoints'], key=lambda x: x['Timestamp'])
                avg_cpu = sum(d['Average'] for d in datapoints) / len(datapoints)
                max_cpu = max(d['Maximum'] for d in datapoints)
                min_cpu = min(d['Minimum'] for d in datapoints)
                
                # Generar recomendaciones
                recommendations = []
                current_cost = self._estimate_instance_cost(instance_type)
                
                if avg_cpu < 10:
                    recommendations.append({
                        'priority': 'HIGH',
                        'action': 'STOP or TERMINATE',
                        'reason': f'Very low CPU utilization (avg {avg_cpu:.1f}%)',
                        'potential_savings': round(current_cost, 2)
                    })
                elif avg_cpu < 25:
                    smaller_type = self._suggest_smaller_instance(instance_type)
                    if smaller_type:
                        new_cost = self._estimate_instance_cost(smaller_type)
                        recommendations.append({
                            'priority': 'HIGH',
                            'action': f'DOWNSIZE to {smaller_type}',
                            'reason': f'Low CPU utilization (avg {avg_cpu:.1f}%)',
                            'potential_savings': round(current_cost - new_cost, 2)
                        })
                
                if avg_cpu > 80:
                    larger_type = self._suggest_larger_instance(instance_type)
                    if larger_type:
                        recommendations.append({
                            'priority': 'MEDIUM',
                            'action': f'UPSIZE to {larger_type}',
                            'reason': f'High CPU utilization (avg {avg_cpu:.1f}%)',
                            'potential_savings': 0
                        })
                
                # Recomendación de Savings Plans
                if state == 'running' and not recommendations:
                    recommendations.append({
                        'priority': 'MEDIUM',
                        'action': 'Purchase Savings Plan or Reserved Instance',
                        'reason': 'Instance has good utilization and runs 24/7',
                        'potential_savings': round(current_cost * 0.4, 2)
                    })
                
                return {
                    'success': True,
                    'instance_id': instance_id,
                    'name': name,
                    'instance_type': instance_type,
                    'state': state,
                    'analysis_period_days': days,
                    'metrics': {
                        'avg_cpu': round(avg_cpu, 2),
                        'max_cpu': round(max_cpu, 2),
                        'min_cpu': round(min_cpu, 2),
                        'datapoints': len(datapoints)
                    },
                    'current_monthly_cost': round(current_cost, 2),
                    'recommendations': recommendations,
                    'currency': 'USD'
                }
            else:
                return {
                    'success': False,
                    'error': 'No CloudWatch metrics available for this instance',
                    'note': 'Instance may be too new or CloudWatch monitoring is not enabled'
                }
            
        except ClientError as e:
            logger.error(f"Error getting instance recommendations: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _estimate_instance_cost(self, instance_type: str) -> float:
        """Estima el costo mensual de una instancia (on-demand pricing)"""
        pricing_map = {
            't2.micro': 8.47, 't2.small': 16.79, 't2.medium': 33.87, 't2.large': 67.74,
            't3.micro': 7.59, 't3.small': 15.18, 't3.medium': 30.37, 't3.large': 60.74, 't3.xlarge': 121.47, 't3.2xlarge': 242.94,
            't4g.micro': 6.13, 't4g.small': 12.26, 't4g.medium': 24.53, 't4g.large': 49.06,
            'm5.large': 70.08, 'm5.xlarge': 140.16, 'm5.2xlarge': 280.32, 'm5.4xlarge': 560.64,
            'm6g.large': 56.21, 'm6g.xlarge': 112.42, 'm6g.2xlarge': 224.84,
            'c5.large': 62.05, 'c5.xlarge': 124.10, 'c5.2xlarge': 248.20,
            'r5.large': 91.98, 'r5.xlarge': 183.96, 'r5.2xlarge': 367.92,
        }
        return pricing_map.get(instance_type, 73.00)  # Default ~$0.10/hour
    
    def _suggest_smaller_instance(self, instance_type: str) -> Optional[str]:
        """Sugiere un tipo de instancia más pequeño"""
        downsize_map = {
            't3.2xlarge': 't3.xlarge', 't3.xlarge': 't3.large', 't3.large': 't3.medium', 't3.medium': 't3.small',
            'm5.4xlarge': 'm5.2xlarge', 'm5.2xlarge': 'm5.xlarge', 'm5.xlarge': 'm5.large',
            'c5.2xlarge': 'c5.xlarge', 'c5.xlarge': 'c5.large',
            'r5.2xlarge': 'r5.xlarge', 'r5.xlarge': 'r5.large',
        }
        return downsize_map.get(instance_type)
    
    def _suggest_larger_instance(self, instance_type: str) -> Optional[str]:
        """Sugiere un tipo de instancia más grande"""
        upsize_map = {
            't3.small': 't3.medium', 't3.medium': 't3.large', 't3.large': 't3.xlarge', 't3.xlarge': 't3.2xlarge',
            'm5.large': 'm5.xlarge', 'm5.xlarge': 'm5.2xlarge', 'm5.2xlarge': 'm5.4xlarge',
            'c5.large': 'c5.xlarge', 'c5.xlarge': 'c5.2xlarge',
            'r5.large': 'r5.xlarge', 'r5.xlarge': 'r5.2xlarge',
        }
        return upsize_map.get(instance_type)
    
    def generate_cost_report(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        report_type: str = "monthly"
    ) -> Dict[str, Any]:
        """
        Genera un informe HTML interactivo con gráficos de costos
        
        Args:
            start_date: Fecha inicio (YYYY-MM-DD)
            end_date: Fecha fin (YYYY-MM-DD)
            report_type: Tipo de reporte ("monthly", "daily", "services", "full")
        """
        try:
            import os
            from datetime import datetime, timedelta
            
            # Fechas por defecto
            if not end_date:
                end_date = datetime.now().date()
            else:
                end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            
            if not start_date:
                if report_type == "monthly":
                    start_date = end_date.replace(day=1)
                else:
                    start_date = end_date - timedelta(days=30)
            else:
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            
            # Obtener datos
            ce_client = self._get_ce_client()
            
            # 1. Costos por servicio
            services_response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': (end_date + timedelta(days=1)).strftime('%Y-%m-%d')
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost'],
                GroupBy=[{'Type': 'DIMENSION', 'Key': 'SERVICE'}]
            )
            
            services_data = []
            total_cost = 0
            for result in services_response['ResultsByTime']:
                for group in result['Groups']:
                    service = group['Keys'][0]
                    cost = float(group['Metrics']['UnblendedCost']['Amount'])
                    if cost > 0:
                        services_data.append({'service': service, 'cost': cost})
                        total_cost += cost
            
            services_data.sort(key=lambda x: x['cost'], reverse=True)
            top_services = services_data[:10]
            
            # 2. Costos diarios
            daily_response = ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': (end_date + timedelta(days=1)).strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost']
            )
            
            daily_data = []
            for result in daily_response['ResultsByTime']:
                daily_data.append({
                    'date': result['TimePeriod']['Start'],
                    'cost': float(result['Total']['UnblendedCost']['Amount'])
                })
            
            # Generar HTML
            html_content = self._generate_html_report(
                start_date=start_date.strftime('%Y-%m-%d'),
                end_date=end_date.strftime('%Y-%m-%d'),
                total_cost=total_cost,
                services_data=top_services,
                daily_data=daily_data,
                report_type=report_type
            )
            
            # Guardar archivo
            report_filename = f"aws_cost_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            report_path = os.path.join(os.getcwd(), report_filename)
            
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            return {
                'success': True,
                'report_path': report_path,
                'report_filename': report_filename,
                'total_cost': round(total_cost, 2),
                'period': f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}",
                'message': f'Report generated successfully: {report_filename}'
            }
            
        except Exception as e:
            logger.error(f"Error generating cost report: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _generate_html_report(
        self,
        start_date: str,
        end_date: str,
        total_cost: float,
        services_data: List[Dict],
        daily_data: List[Dict],
        report_type: str
    ) -> str:
        """Genera el contenido HTML del reporte"""
        
        # Preparar datos para gráficos
        services_labels = [s['service'][:30] for s in services_data]
        services_costs = [s['cost'] for s in services_data]
        
        daily_labels = [d['date'] for d in daily_data]
        daily_costs = [d['cost'] for d in daily_data]
        
        # Colores para el gráfico de pie
        colors = [
            '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF',
            '#FF9F40', '#FF6384', '#C9CBCF', '#4BC0C0', '#FF6384'
        ]
        
        html = f'''<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AWS Cost Report - {start_date} to {end_date}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            padding: 20px;
            color: #333;
        }}
        
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            overflow: hidden;
        }}
        
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            text-align: center;
        }}
        
        .header h1 {{
            font-size: 2.5em;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
        }}
        
        .header .period {{
            font-size: 1.2em;
            opacity: 0.9;
        }}
        
        .summary {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            padding: 40px;
            background: #f8f9fa;
        }}
        
        .summary-card {{
            background: white;
            padding: 30px;
            border-radius: 15px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            text-align: center;
            transition: transform 0.3s ease;
        }}
        
        .summary-card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 8px 12px rgba(0,0,0,0.15);
        }}
        
        .summary-card .value {{
            font-size: 2.5em;
            font-weight: bold;
            color: #667eea;
            margin: 10px 0;
        }}
        
        .summary-card .label {{
            font-size: 1em;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        
        .charts {{
            padding: 40px;
        }}
        
        .chart-container {{
            background: white;
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 30px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        
        .chart-container h2 {{
            color: #667eea;
            margin-bottom: 20px;
            font-size: 1.8em;
        }}
        
        .chart-wrapper {{
            position: relative;
            height: 400px;
        }}
        
        .table-container {{
            padding: 40px;
            background: #f8f9fa;
        }}
        
        table {{
            width: 100%;
            background: white;
            border-radius: 15px;
            overflow: hidden;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        
        th {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            text-align: left;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        
        td {{
            padding: 15px 20px;
            border-bottom: 1px solid #eee;
        }}
        
        tr:hover {{
            background: #f8f9fa;
        }}
        
        .cost-cell {{
            font-weight: bold;
            color: #667eea;
        }}
        
        .footer {{
            background: #2d3748;
            color: white;
            padding: 30px;
            text-align: center;
        }}
        
        .footer p {{
            opacity: 0.8;
        }}
        
        @media print {{
            body {{
                background: white;
                padding: 0;
            }}
            
            .container {{
                box-shadow: none;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 AWS Cost Analysis Report</h1>
            <p class="period">{start_date} to {end_date}</p>
        </div>
        
        <div class="summary">
            <div class="summary-card">
                <div class="label">Total Cost</div>
                <div class="value">${total_cost:,.2f}</div>
            </div>
            <div class="summary-card">
                <div class="label">Services</div>
                <div class="value">{len(services_data)}</div>
            </div>
            <div class="summary-card">
                <div class="label">Avg Daily</div>
                <div class="value">${sum(daily_costs)/len(daily_costs):,.2f}</div>
            </div>
            <div class="summary-card">
                <div class="label">Top Service</div>
                <div class="value" style="font-size: 1.2em;">{services_data[0]['service'][:20]}</div>
            </div>
        </div>
        
        <div class="charts">
            <div class="chart-container">
                <h2>💰 Daily Cost Trend</h2>
                <div class="chart-wrapper">
                    <canvas id="dailyChart"></canvas>
                </div>
            </div>
            
            <div class="chart-container">
                <h2>🎯 Top 10 Services by Cost</h2>
                <div class="chart-wrapper">
                    <canvas id="servicesChart"></canvas>
                </div>
            </div>
            
            <div class="chart-container">
                <h2>📈 Cost Distribution</h2>
                <div class="chart-wrapper">
                    <canvas id="pieChart"></canvas>
                </div>
            </div>
        </div>
        
        <div class="table-container">
            <h2 style="color: #667eea; margin-bottom: 20px; font-size: 1.8em;">📋 Detailed Service Breakdown</h2>
            <table>
                <thead>
                    <tr>
                        <th>#</th>
                        <th>Service</th>
                        <th>Cost</th>
                        <th>% of Total</th>
                    </tr>
                </thead>
                <tbody>
'''
        
        for i, service in enumerate(services_data, 1):
            percentage = (service['cost'] / total_cost * 100) if total_cost > 0 else 0
            html += f'''
                    <tr>
                        <td>{i}</td>
                        <td>{service['service']}</td>
                        <td class="cost-cell">${service['cost']:,.2f}</td>
                        <td>{percentage:.1f}%</td>
                    </tr>
'''
        
        html += f'''
                </tbody>
            </table>
        </div>
        
        <div class="footer">
            <p>Generated by AWS Cost Explorer MCP Server</p>
            <p>Report Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>
    </div>
    
    <script>
        // Daily Cost Chart
        const dailyCtx = document.getElementById('dailyChart').getContext('2d');
        new Chart(dailyCtx, {{
            type: 'line',
            data: {{
                labels: {daily_labels},
                datasets: [{{
                    label: 'Daily Cost ($)',
                    data: {daily_costs},
                    borderColor: '#667eea',
                    backgroundColor: 'rgba(102, 126, 234, 0.1)',
                    borderWidth: 3,
                    fill: true,
                    tension: 0.4,
                    pointRadius: 4,
                    pointHoverRadius: 6
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        display: true,
                        position: 'top'
                    }},
                    tooltip: {{
                        mode: 'index',
                        intersect: false,
                        callbacks: {{
                            label: function(context) {{
                                return 'Cost: $' + context.parsed.y.toFixed(2);
                            }}
                        }}
                    }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{
                            callback: function(value) {{
                                return '$' + value.toFixed(2);
                            }}
                        }}
                    }}
                }}
            }}
        }});
        
        // Services Bar Chart
        const servicesCtx = document.getElementById('servicesChart').getContext('2d');
        new Chart(servicesCtx, {{
            type: 'bar',
            data: {{
                labels: {services_labels},
                datasets: [{{
                    label: 'Cost ($)',
                    data: {services_costs},
                    backgroundColor: 'rgba(102, 126, 234, 0.8)',
                    borderColor: '#667eea',
                    borderWidth: 2
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        display: false
                    }},
                    tooltip: {{
                        callbacks: {{
                            label: function(context) {{
                                return 'Cost: $' + context.parsed.y.toFixed(2);
                            }}
                        }}
                    }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{
                            callback: function(value) {{
                                return '$' + value.toFixed(2);
                            }}
                        }}
                    }},
                    x: {{
                        ticks: {{
                            maxRotation: 45,
                            minRotation: 45
                        }}
                    }}
                }}
            }}
        }});
        
        // Pie Chart
        const pieCtx = document.getElementById('pieChart').getContext('2d');
        new Chart(pieCtx, {{
            type: 'doughnut',
            data: {{
                labels: {services_labels},
                datasets: [{{
                    data: {services_costs},
                    backgroundColor: {colors},
                    borderWidth: 2,
                    borderColor: '#fff'
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        position: 'right',
                        labels: {{
                            boxWidth: 15,
                            padding: 15
                        }}
                    }},
                    tooltip: {{
                        callbacks: {{
                            label: function(context) {{
                                const label = context.label || '';
                                const value = context.parsed || 0;
                                const total = context.dataset.data.reduce((a, b) => a + b, 0);
                                const percentage = ((value / total) * 100).toFixed(1);
                                return label + ': $' + value.toFixed(2) + ' (' + percentage + '%)';
                            }}
                        }}
                    }}
                }}
            }}
        }});
    </script>
</body>
</html>
'''
        
        return html
    
    def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Maneja requests MCP"""
        method = request.get('method')
        params = request.get('params', {})
        request_id = request.get('id')
        
        # Manejar métodos del protocolo MCP
        if method == 'initialize':
            response = {
                'protocolVersion': '2024-11-05',
                'capabilities': {
                    'tools': {}
                },
                'serverInfo': {
                    'name': 'aws-cost-explorer',
                    'version': '1.0.0'
                }
            }
        elif method == 'initialized':
            # Notificación de que la inicialización está completa
            return {}
        elif method == 'tools/list':
            response = self.list_tools()
        elif method == 'tools/call':
            response = self.call_tool(params)
        else:
            return {
                'jsonrpc': '2.0',
                'id': request_id,
                'error': {
                    'code': -32601,
                    'message': f'Method not found: {method}'
                }
            }
        
        # Formatear respuesta según protocolo JSON-RPC 2.0
        if request_id is not None:
            return {
                'jsonrpc': '2.0',
                'id': request_id,
                'result': response
            }
        else:
            return response
    
    def list_tools(self) -> Dict[str, Any]:
        """Lista todas las herramientas disponibles"""
        return {
            'tools': [
                {
                    'name': 'get_current_costs',
                    'description': 'Get current AWS costs for a specific period',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'period': {
                                'type': 'string',
                                'enum': ['today', 'week', 'month', 'quarter', 'year'],
                                'description': 'Time period to query'
                            },
                            'granularity': {
                                'type': 'string',
                                'enum': ['DAILY', 'MONTHLY'],
                                'description': 'Data granularity'
                            }
                        }
                    }
                },
                {
                    'name': 'get_costs_by_service',
                    'description': 'Get cost breakdown by AWS service',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'start_date': {'type': 'string', 'description': 'Start date (YYYY-MM-DD)'},
                            'end_date': {'type': 'string', 'description': 'End date (YYYY-MM-DD)'},
                            'top_n': {'type': 'integer', 'description': 'Top N most expensive services'}
                        }
                    }
                },
                {
                    'name': 'get_cost_forecast',
                    'description': 'Get cost forecast for future months',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'months': {'type': 'integer', 'description': 'Number of months to forecast'}
                        }
                    }
                },
                {
                    'name': 'get_cost_anomalies',
                    'description': 'Detect cost anomalies and unusual spending',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'days': {'type': 'integer', 'description': 'Number of days to analyze'}
                        }
                    }
                },
                {
                    'name': 'get_savings_recommendations',
                    'description': 'Get AWS cost savings recommendations',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'category': {
                                'type': 'string',
                                'enum': ['compute', 'storage', 'database', 'all'],
                                'description': 'Category of recommendations'
                            }
                        }
                    }
                },
                {
                    'name': 'get_costs_by_tag',
                    'description': 'Get costs grouped by AWS resource tags',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'tag_key': {'type': 'string', 'description': 'Tag key to group by'},
                            'start_date': {'type': 'string', 'description': 'Start date'},
                            'end_date': {'type': 'string', 'description': 'End date'}
                        },
                        'required': ['tag_key']
                    }
                },
                {
                    'name': 'get_cost_trends',
                    'description': 'Analyze cost trends over time',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'months': {'type': 'integer', 'description': 'Number of months to analyze'}
                        }
                    }
                },
                {
                    'name': 'get_ri_coverage',
                    'description': 'Get Reserved Instance coverage information',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {}
                    }
                },
                {
                    'name': 'get_daily_costs',
                    'description': 'Get daily costs for a specific period, optionally grouped by service',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'start_date': {
                                'type': 'string',
                                'description': 'Start date (YYYY-MM-DD)'
                            },
                            'end_date': {
                                'type': 'string',
                                'description': 'End date (YYYY-MM-DD)'
                            },
                            'group_by_service': {
                                'type': 'boolean',
                                'description': 'Group costs by service (default: false)'
                            }
                        },
                        'required': ['start_date', 'end_date']
                    }
                },
                {
                    'name': 'get_yearly_costs',
                    'description': 'Get monthly cost breakdown for a specific year',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'year': {
                                'type': 'integer',
                                'description': 'Year to analyze (e.g., 2023, 2024, 2025)'
                            }
                        },
                        'required': ['year']
                    }
                },
                {
                    'name': 'get_ec2_instances',
                    'description': 'List EC2 instances with cost estimates and details',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'state': {
                                'type': 'string',
                                'enum': ['running', 'stopped', 'all'],
                                'description': 'Filter instances by state (default: running)'
                            }
                        }
                    }
                },
                {
                    'name': 'get_ec2_cost_optimization',
                    'description': 'Analyze all EC2 instances and provide cost optimization recommendations based on CPU utilization',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'days': {
                                'type': 'integer',
                                'description': 'Number of days to analyze metrics (default: 7)'
                            }
                        }
                    }
                },
                {
                    'name': 'get_instance_recommendations',
                    'description': 'Get detailed cost optimization recommendations for a specific EC2 instance',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'instance_id': {
                                'type': 'string',
                                'description': 'EC2 instance ID (e.g., i-1234567890abcdef0)'
                            },
                            'days': {
                                'type': 'integer',
                                'description': 'Number of days to analyze metrics (default: 7)'
                            }
                        },
                        'required': ['instance_id']
                    }
                },
                {
                    'name': 'generate_cost_report',
                    'description': 'Generate an interactive HTML report with charts and graphs for AWS costs',
                    'inputSchema': {
                        'type': 'object',
                        'properties': {
                            'start_date': {
                                'type': 'string',
                                'description': 'Start date (YYYY-MM-DD). Defaults to first day of current month'
                            },
                            'end_date': {
                                'type': 'string',
                                'description': 'End date (YYYY-MM-DD). Defaults to today'
                            },
                            'report_type': {
                                'type': 'string',
                                'enum': ['monthly', 'daily', 'services', 'full'],
                                'description': 'Type of report to generate (default: monthly)'
                            }
                        }
                    }
                }
            ]
        }
    
    def call_tool(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Ejecuta una herramienta"""
        tool_name = params.get('name')
        arguments = params.get('arguments', {})
        
        if tool_name not in self.tools:
            return {'error': f'Unknown tool: {tool_name}'}
        
        try:
            result = self.tools[tool_name](**arguments)
            return {'content': [{'type': 'text', 'text': json.dumps(result, indent=2)}]}
        except Exception as e:
            logger.error(f"Error calling tool {tool_name}: {e}")
            return {'error': str(e)}
    
    def run(self):
        """Ejecuta el servidor MCP"""
        logger.info("AWS Cost Explorer MCP Server started")
        
        try:
            for line in sys.stdin:
                try:
                    line = line.strip()
                    if not line:
                        continue
                        
                    request = json.loads(line)
                    logger.debug(f"Received request: {request.get('method')}")
                    
                    response = self.handle_request(request)
                    
                    # Solo enviar respuesta si no está vacía
                    if response:
                        print(json.dumps(response))
                        sys.stdout.flush()
                        
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON: {e}")
                    error_response = {
                        'jsonrpc': '2.0',
                        'id': None,
                        'error': {
                            'code': -32700,
                            'message': 'Parse error'
                        }
                    }
                    print(json.dumps(error_response))
                    sys.stdout.flush()
                except Exception as e:
                    logger.error(f"Error processing request: {e}")
                    error_response = {
                        'jsonrpc': '2.0',
                        'id': None,
                        'error': {
                            'code': -32603,
                            'message': f'Internal error: {str(e)}'
                        }
                    }
                    print(json.dumps(error_response))
                    sys.stdout.flush()
        except KeyboardInterrupt:
            logger.info("Server stopped by user")
        except Exception as e:
            logger.error(f"Fatal error: {e}")
            sys.exit(1)


if __name__ == '__main__':
    server = AWSCostMCPServer()
    server.run()
