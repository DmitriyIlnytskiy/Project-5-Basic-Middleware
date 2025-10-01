import re
import time
from wsgiref.simple_server import make_server


#Template Engine
class TemplateEngine:
    def render(self, template_path: str, context: dict) -> str:
        with open(template_path, "r") as f:
            template = f.read()
        template = self._render_for(template, context)          #Part 4
        template = self._render_conditionals(template, context) #Parts 2, 3
        template = self._render_vars(template, context)         #Part 1
        return template
    
    #Part 1: Variables (with eval)
    def _render_vars(self, template: str, context: dict) -> str:
        def replace_var(match):
            expr = match.group(1).strip()
            try:
                # Safe eval(): Global scope is empty — preventing access to built-in functions or system operations.
                #Context is passed as locals — only user-defined data is accessible.
                return str(eval(expr, {}, context))
            except Exception:
                return ""  # unknown vars: ""
        return re.sub(r"\{\{\s*(.*?)\s*\}\}", replace_var, template)
    
    #Part 2-3: Conditionals
    def _render_conditionals(self, template: str, context: dict) -> str:
        pattern = r"\{% if (.*?) %\}(.*?)\{% endif %\}"
        def eval_block(match):
            #pattern has two capture groups in the regex:
            #everything between {% if and %} (the condition).
            #everything between {% ... %} and {% endif %} (the block content).

            #strip() Remove spaces at the beginning and at the end of the string
            condition = match.group(1).strip() #condition
            block = match.group(2) #block content
            
            # Split into if/elif/else
            parts = re.split(r"\{% (elif .*?|else) %\}", block)
            conditions = re.findall(r"\{% (elif .*?|else) %\}", block)
            blocks = [("if " + condition, parts[0])]

            #zip(conditions, parts[1:]) binds each elif/else with the text that belongs to it
            for cond, content in zip(conditions, parts[1:]):
                if cond.startswith("elif"):
                    blocks.append((cond, content))
                else:
                    blocks.append(("else", content))
            for cond, content in blocks:
                if cond == "else":
                    return content
                else:
                    expr = cond.replace("elif", "").replace("if", "").strip()
                    try:
                        if eval(expr, {}, context):  # Safe eval
                            return content
                    except Exception:
                        pass
            return ""
        #With re.S: .  will match a newline
        return re.sub(pattern, eval_block, template, flags=re.S)
    
    #Part 4: Loop
    def _render_for(self, template: str, context: dict) -> str:
        pattern = r"\{% for (\w+) in (\w+) %\}(.*?)\{% endfor %\}"
        def render_loop(match):
            var_name, list_name, block = match.groups()
            result = ""
            items = context.get(list_name, [])
            for item in items:
                local_context = dict(context)
                local_context[var_name] = item
                # Allow eval in inner variables
                result += self._render_vars(block, local_context)
            return result
        return re.sub(pattern, render_loop, template, flags=re.S)
    
#//////////////////////////////////////////////////////////

#Router + Middleware
class MyFramework:
    def __init__(self):
        self.routes = []
        self.engine = TemplateEngine()
        self.middlewares = []   # store all middleware

    # Part 1
    def add_middleware(self, middleware):
        self.middlewares.append(middleware)

    # Part 1 decorator for middleware
    def middleware(self, type_: str):
        def decorator(func):
            self.middlewares.append(func)
            return func
        return decorator

    def __call__(self, environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ["PATH_INFO"]

        # Look for a route match
        for route_method, path_regex, param_names, handler in self.routes:
            if method == route_method:
                match = re.fullmatch(path_regex, path)
                if match:
                    # Extract parameters as kwargs
                    kwargs = {name: value for name, value in zip(param_names, match.groups())}

                    # Part 2 Middleware Execution Chain
                    final_handler = handler
                    #wrap around final handler
                    for mw in reversed(self.middlewares):  # reverse order(like an onion, first added should run first)
                        next_handler = final_handler
                        #creates a new function (wrapper) for each middleware
                        # ensures the middleware (mw) calls the next item in the chain (nxt)
                        def make_wrapper(mw, nxt):
                            def wrapper(**kw):
                                return mw(environ, kw, nxt)
                            return wrapper
                        #create chain
                        final_handler = make_wrapper(mw, next_handler)

                    # Run the final wrapped handler
                    response_text = final_handler(**kwargs)
                    #check for html
                    content_type = "text/html" if response_text.strip().startswith("<") else "text/plain"
                    start_response("200 OK", [("Content-Type", content_type)])
                    return [response_text.encode("utf-8")]

        # Not found
        start_response("404 Not Found", [("Content-Type", "text/plain")])
        return [b"404 Not Found"]
    
    def get(self, path):
        return self._add_route("GET", path)
    
    def post(self, path):
        return self._add_route("POST", path)
    
    def _add_route(self, method, path):
        param_names = []
        regex_parts = []
        #iterates over each segment of the path(removing slashes)
        for part in path.strip("/").split("/"):
            #check if segment is a variable (<name>)
            if part.startswith("<") and part.endswith(">"):
                #removing brackets ( )
                name = part[1:-1]
                param_names.append(name)
                #add regex pattern that maches one or more chars exept slashs
                regex_parts.append("([^/]+)")
            else:
                #static part like 'hello' ....
                regex_parts.append(part)
        # constructs the final full regex pattern
        path_regex = "^/" + "/".join(regex_parts) + "$"
        def decorator(func):
            self.routes.append((method, path_regex, param_names, func))
            return func
        return decorator
    
#/////////////////////////////////////////////////////////////////////

#App instance
app = MyFramework()

# Part 3
# Middleware example: Logging
def logging_middleware(environ, kwargs, call_next):
    path = environ["PATH_INFO"]
    print(f"[LOG] Before request: {path}")
    result = call_next(**kwargs)
    print(f"[LOG] After request: {path}")
    return result

# Middleware example: Timing
def timing_middleware(environ, kwargs, call_next):
    start = time.time()
    result = call_next(**kwargs)
    duration = time.time() - start
    print(f"[TIME] Request took {duration:.4f} seconds")
    return result + f"\n<!-- X-Process-Time: {duration:.4f} -->"

# Middleware example: Authorization
def auth_middleware(environ, kwargs, call_next):
    token = environ.get("HTTP_AUTHORIZATION")
    if token != "Bearer secret123":
        return "<h1>401 Unauthorized</h1>"
    return call_next(**kwargs)

# Middleware example: footer
def footer_middleware(environ, kwargs, call_next):
    result = call_next(**kwargs)
    return result + "\n<!-- Footer injected by middleware -->"

# Register middleware (global)
app.add_middleware(logging_middleware)
app.add_middleware(timing_middleware)
app.add_middleware(auth_middleware)
app.add_middleware(footer_middleware)

#////////////////////////////////////////

# Routes 
# Part 1
@app.get("/hello/<name>/<age>/<city>")
def greeting(name, age, city):
    context = {"name": name, "age": int(age), "city": city}
    return app.engine.render("templates/greeting.html", context)

# Part 2
@app.get("/profile/<name>/<age>")
def profile(name, age):
    context = {"name": name, "age": int(age)}
    return app.engine.render("templates/profile.html", context)

# Part 3
@app.get("/status/<temperature>")
def status(temperature):
    context = {"temperature": int(temperature)}
    return app.engine.render("templates/status.html", context)

# Part 4
@app.get("/tasks")
def tasks():
    context = {"tasks": ["Write code", "Review notes", "Run server", "Test app"]}
    return app.engine.render("templates/tasks.html", context)

# Middleware test routes
@app.get("/log-test")
def log_test():
    return "<h1>Log Middleware Test</h1>"

@app.get("/time-test")
def time_test():
    return "<h1>Timing Middleware Test</h1>"

@app.get("/secure")
def secure():
    return "<h1>Secure Data</h1>"

@app.get("/footer-test")
def footer_test():
    return "Hello with footer"

# Run server
if __name__ == "__main__":
    with make_server("127.0.0.1", 8000, app) as server:
        print("Serving on http://127.0.0.1:8000")
        server.serve_forever()
