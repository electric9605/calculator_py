from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, List, Union
import re
import operator

app = FastAPI(title="Calculator API", description="Simple calculator with expression support")


class OperationRequest(BaseModel):
    a: float
    b: float


class ExpressionRequest(BaseModel):
    a: float
    op: str
    b: float


class ComplexExpressionRequest(BaseModel):
    expression: str


class EvaluateExpressionRequest(BaseModel):
    expression: Optional[str] = None


class ExpressionStateResponse(BaseModel):
    expression: str
    result: Optional[float] = None


class ResultResponse(BaseModel):
    result: float


class ExpressionHistoryResponse(BaseModel):
    expressions: List[ExpressionStateResponse]


class ErrorResponse(BaseModel):
    detail: str


class ExpressionNode:
    def __init__(self, left=None, op=None, right=None, value=None):
        self.left = left
        self.op = op
        self.right = right
        self.value = value

    def evaluate(self) -> float:
        if self.value is not None:
            return self.value
        if self.left is None or self.right is None or self.op is None:
            raise ValueError("Invalid expression node")
        left_val = self.left.evaluate()
        right_val = self.right.evaluate()
        ops = {
            '+': operator.add,
            '-': operator.sub,
            '*': operator.mul,
            '/': operator.truediv,
        }
        if self.op not in ops:
            raise ValueError(f"Unknown operation: {self.op}")
        if self.op == '/' and right_val == 0:
            raise ZeroDivisionError("Division by zero")
        return ops[self.op](left_val, right_val)

    def to_string(self) -> str:
        if self.value is not None:
            return str(self.value)
        left_str = self.left.to_string()
        right_str = self.right.to_string()
        if self.left.left is not None or self.left.right is not None:
            left_str = f"({left_str})"
        if self.right.left is not None or self.right.right is not None:
            right_str = f"({right_str})"
        return f"{left_str} {self.op} {right_str}"


class ExpressionStore:
    def __init__(self):
        self.expressions: List[ExpressionNode] = []
        self.variables: Dict[str, float] = {}
        self.expression_counter: int = 0

    def add_operation(self, a: float, op: str, b: float) -> ExpressionNode:
        if op not in ['+', '-', '*', '/']:
            raise ValueError(f"Invalid operation: {op}")
        if op == '/' and b == 0:
            raise ZeroDivisionError("Division by zero")
        node = ExpressionNode(
            left=ExpressionNode(value=a),
            op=op,
            right=ExpressionNode(value=b)
        )
        self.expressions.append(node)
        return node

    def add_expression_node(self, node: ExpressionNode) -> ExpressionNode:
        self.expressions.append(node)
        return node

    def get_latest_expression(self) -> Optional[ExpressionNode]:
        if not self.expressions:
            return None
        return self.expressions[-1]

    def get_all_expressions(self) -> List[ExpressionStateResponse]:
        return [
            ExpressionStateResponse(
                expression=node.to_string(),
                result=node.evaluate()
            )
            for node in self.expressions
        ]


store = ExpressionStore()


@app.post("/calculate/add", response_model=ResultResponse)
def add(request: OperationRequest):
    result = request.a + request.b
    return ResultResponse(result=result)


@app.post("/calculate/subtract", response_model=ResultResponse)
def subtract(request: OperationRequest):
    result = request.a - request.b
    return ResultResponse(result=result)


@app.post("/calculate/multiply", response_model=ResultResponse)
def multiply(request: OperationRequest):
    result = request.a * request.b
    return ResultResponse(result=result)


@app.post("/calculate/divide", response_model=ResultResponse)
def divide(request: OperationRequest):
    if request.b == 0:
        raise HTTPException(status_code=400, detail="Division by zero")
    result = request.a / request.b
    return ResultResponse(result=result)


@app.post("/expression/create", response_model=ExpressionStateResponse)
def create_expression(request: ExpressionRequest):
    if request.op not in ['+', '-', '*', '/']:
        raise HTTPException(status_code=400, detail=f"Invalid operation: {request.op}")
    if request.op == '/' and request.b == 0:
        raise HTTPException(status_code=400, detail="Division by zero")
    try:
        node = store.add_operation(request.a, request.op, request.b)
        return ExpressionStateResponse(
            expression=node.to_string(),
            result=node.evaluate()
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/expression/complex", response_model=ResultResponse)
def parse_and_evaluate_complex_expression(request: ComplexExpressionRequest):
    expression = request.expression
    try:
        result = parse_and_evaluate(expression, store.variables)
        return ResultResponse(result=result)
    except ZeroDivisionError:
        raise HTTPException(status_code=400, detail="Division by zero in expression")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error parsing expression: {str(e)}")


def parse_and_evaluate(expression: str, variables: Dict[str, float] = None) -> float:
    if variables is None:
        variables = {}

    expression = expression.replace(' ', '')

    tokens = tokenize(expression)

    ast = parse_expression(tokens, variables)

    result = ast.evaluate()
    return result


def tokenize(expression: str) -> List[str]:
    tokens = []
    i = 0
    while i < len(expression):
        char = expression[i]

        if char in '()':
            tokens.append(char)
            i += 1
        elif char in '+-*/':
            if char == '-' and (not tokens or tokens[-1] in '(+-*/'):
                num_str = '-'
                i += 1
                while i < len(expression) and (expression[i].isdigit() or expression[i] == '.'):
                    num_str += expression[i]
                    i += 1
                if num_str == '-' or num_str == '-.':
                    tokens.append(char)
                else:
                    tokens.append(num_str)
            else:
                tokens.append(char)
                i += 1
        elif char.isdigit() or char == '.':
            num_str = ''
            while i < len(expression) and (expression[i].isdigit() or expression[i] == '.'):
                num_str += expression[i]
                i += 1
            tokens.append(num_str)
        elif char.isalpha() or char == '_':
            var_str = ''
            while i < len(expression) and (expression[i].isalnum() or expression[i] == '_'):
                var_str += expression[i]
                i += 1
            tokens.append(var_str)
        else:
            i += 1

    return tokens


def parse_expression(tokens: List[str], variables: Dict[str, float], pos: int = 0) -> ExpressionNode:
    node, pos = parse_addition_subtraction(tokens, variables, pos)
    return node


def parse_addition_subtraction(tokens: List[str], variables: Dict[str, float], pos: int):
    left, pos = parse_multiplication_division(tokens, variables, pos)

    while pos < len(tokens) and tokens[pos] in '+-':
        op = tokens[pos]
        pos += 1
        right, pos = parse_multiplication_division(tokens, variables, pos)
        left = ExpressionNode(left=left, op=op, right=right)

    return left, pos


def parse_multiplication_division(tokens: List[str], variables: Dict[str, float], pos: int):
    left, pos = parse_primary(tokens, variables, pos)

    while pos < len(tokens) and tokens[pos] in '*/':
        op = tokens[pos]
        pos += 1
        right, pos = parse_primary(tokens, variables, pos)
        left = ExpressionNode(left=left, op=op, right=right)

    return left, pos


def parse_primary(tokens: List[str], variables: Dict[str, float], pos: int):
    if pos >= len(tokens):
        raise ValueError("Unexpected end of expression")

    token = tokens[pos]

    if token == '(':
        pos += 1
        node, pos = parse_expression(tokens, variables, pos)
        if pos >= len(tokens) or tokens[pos] != ')':
            raise ValueError("Missing closing parenthesis")
        pos += 1
        return node, pos

    if is_number(token):
        return ExpressionNode(value=float(token)), pos + 1

    if token in variables:
        return ExpressionNode(value=variables[token]), pos + 1

    raise ValueError(f"Unexpected token: {token}")


def is_number(token: str) -> bool:
    try:
        float(token)
        return True
    except ValueError:
        return False


@app.get("/expression/view", response_model=ExpressionStateResponse)
def view_current_expression():
    node = store.get_latest_expression()
    if node is None:
        raise HTTPException(status_code=404, detail="No expressions have been created yet")
    return ExpressionStateResponse(
        expression=node.to_string(),
        result=node.evaluate()
    )


@app.get("/expression/view/all", response_model=ExpressionHistoryResponse)
def view_all_expressions():
    expressions = store.get_all_expressions()
    if not expressions:
        return ExpressionHistoryResponse(expressions=[])
    return ExpressionHistoryResponse(expressions=expressions)


@app.post("/expression/evaluate", response_model=ResultResponse)
def evaluate_expression(request: EvaluateExpressionRequest = None):
    if request and request.expression:
        try:
            result = parse_and_evaluate(request.expression, store.variables)
            return ResultResponse(result=result)
        except ZeroDivisionError:
            raise HTTPException(status_code=400, detail="Division by zero in expression")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error evaluating expression: {str(e)}")

    node = store.get_latest_expression()
    if node is None:
        raise HTTPException(status_code=404, detail="No expressions have been created yet")
    try:
        result = node.evaluate()
        return ResultResponse(result=result)
    except ZeroDivisionError:
        raise HTTPException(status_code=400, detail="Division by zero in expression")


@app.post("/expression/evaluate/complex")
def evaluate_latest_complex_expression():
    node = store.get_latest_expression()
    if node is None:
        raise HTTPException(status_code=404, detail="No expressions have been created yet")
    try:
        result = node.evaluate()
        return {
            "expression": node.to_string(),
            "result": result
        }
    except ZeroDivisionError:
        raise HTTPException(status_code=400, detail="Division by zero in expression")


@app.post("/expression/combine")
def combine_expressions(expr1_id: int, expr2_id: int, op: str):
    if op not in ['+', '-', '*', '/']:
        raise HTTPException(status_code=400, detail=f"Invalid operation: {op}")

    all_exprs = store.expressions
    if expr1_id < 0 or expr1_id >= len(all_exprs):
        raise HTTPException(status_code=404, detail=f"Expression with id {expr1_id} not found")
    if expr2_id < 0 or expr2_id >= len(all_exprs):
        raise HTTPException(status_code=404, detail=f"Expression with id {expr2_id} not found")

    if op == '/':
        val2 = all_exprs[expr2_id].evaluate()
        if val2 == 0:
            raise HTTPException(status_code=400, detail="Division by zero")

    combined = ExpressionNode(
        left=all_exprs[expr1_id],
        op=op,
        right=all_exprs[expr2_id]
    )
    store.add_expression_node(combined)

    return ExpressionStateResponse(
        expression=combined.to_string(),
        result=combined.evaluate()
    )


@app.post("/variables/set")
def set_variable(name: str, value: float):
    if not name.isidentifier():
        raise HTTPException(status_code=400, detail="Invalid variable name")
    store.variables[name] = value
    return {"message": f"Variable {name} set to {value}"}


@app.get("/variables")
def get_variables():
    return {"variables": store.variables}


@app.delete("/variables/{name}")
def delete_variable(name: str):
    if name not in store.variables:
        raise HTTPException(status_code=404, detail=f"Variable {name} not found")
    del store.variables[name]
    return {"message": f"Variable {name} deleted"}


@app.delete("/expression/clear")
def clear_expressions():
    store.expressions.clear()
    return {"message": "All expressions cleared"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)